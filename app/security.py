"""
Security, authentication, and authorization module.
Implements LDAP integration, JWT tokens, and role-based access control.
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from jose import JWTError, jwt
from passlib.context import CryptContext
from ldap3 import Server, Connection, ALL, SUBTREE
from opentelemetry import trace

from app.config import settings
from app.logging import logger

tracer = trace.get_tracer(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class SecurityManager:
    """Handles authentication, authorization, and LDAP integration."""
    
    def __init__(self):
        self.secret_key = settings.secret_key
        self.algorithm = settings.algorithm
        self.access_token_expire_minutes = settings.access_token_expire_minutes
        
    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """
        Create JWT access token.
        
        Args:
            data: Token payload
            expires_delta: Optional expiration time
            
        Returns:
            JWT token string
        """
        to_encode = data.copy()
        
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=self.access_token_expire_minutes)
            
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
        
        return encoded_jwt
    
    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Verify and decode JWT token.
        
        Args:
            token: JWT token string
            
        Returns:
            Decoded token payload or None if invalid
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except JWTError as e:
            logger.warning(f"Token verification failed: {e}")
            return None
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify password against hash."""
        return pwd_context.verify(plain_password, hashed_password)
    
    def get_password_hash(self, password: str) -> str:
        """Hash password."""
        return pwd_context.hash(password)


class LDAPAuthenticator:
    """LDAP/Active Directory authentication and user information retrieval."""
    
    def __init__(self):
        self.server = Server(settings.ldap_server, get_info=ALL)
        self.bind_dn = settings.ldap_bind_dn
        self.bind_password = settings.ldap_bind_password
        self.user_search_base = settings.ldap_user_search_base
        self.group_search_base = settings.ldap_group_search_base
        
    @tracer.start_as_current_span("ldap.authenticate")
    def authenticate(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """
        Authenticate user against LDAP/AD.
        
        Args:
            username: Username or email
            password: User password
            
        Returns:
            User information dict or None if authentication fails
            
        Notes:
            This method enforces LDAP authentication and cannot be bypassed by LLM logic.
        """
        try:
            # First, bind with service account to search for user
            conn = Connection(self.server, user=self.bind_dn, password=self.bind_password, auto_bind=True)
            
            # Search for user
            search_filter = f"(|(uid={username})(mail={username})(sAMAccountName={username}))"
            conn.search(
                search_base=self.user_search_base,
                search_filter=search_filter,
                search_scope=SUBTREE,
                attributes=["cn", "mail", "displayName", "department", "memberOf"]
            )
            
            if not conn.entries:
                logger.warning(f"User not found in LDAP: {username}")
                return None
            
            user_entry = conn.entries[0]
            user_dn = user_entry.entry_dn
            
            # Try to bind with user credentials
            user_conn = Connection(self.server, user=user_dn, password=password)
            
            if not user_conn.bind():
                logger.warning(f"LDAP authentication failed for user: {username}")
                return None
            
            # Extract user information
            user_info = {
                "username": username,
                "email": str(user_entry.mail) if user_entry.mail else None,
                "full_name": str(user_entry.displayName) if user_entry.displayName else None,
                "department": str(user_entry.department) if user_entry.department else None,
                "ldap_dn": user_dn,
                "groups": [str(group) for group in user_entry.memberOf] if user_entry.memberOf else []
            }
            
            logger.info(f"Successful LDAP authentication for user: {username}")
            user_conn.unbind()
            conn.unbind()
            
            return user_info
            
        except Exception as e:
            logger.error(f"LDAP authentication error: {e}")
            return None
    
    @tracer.start_as_current_span("ldap.get_user_groups")
    def get_user_groups(self, username: str) -> List[str]:
        """
        Get all groups for a user.
        
        Args:
            username: Username
            
        Returns:
            List of group DNs
        """
        try:
            conn = Connection(self.server, user=self.bind_dn, password=self.bind_password, auto_bind=True)
            
            search_filter = f"(|(uid={username})(sAMAccountName={username}))"
            conn.search(
                search_base=self.user_search_base,
                search_filter=search_filter,
                search_scope=SUBTREE,
                attributes=["memberOf"]
            )
            
            if conn.entries:
                user_entry = conn.entries[0]
                groups = [str(group) for group in user_entry.memberOf] if user_entry.memberOf else []
                conn.unbind()
                return groups
            
            conn.unbind()
            return []
            
        except Exception as e:
            logger.error(f"Error fetching user groups: {e}")
            return []


class PermissionManager:
    """
    Manages document permissions and access control.
    
    This class enforces permission rules that CANNOT be overridden by LLM logic.
    All document access must go through these permission checks.
    """
    
    @staticmethod
    def check_document_access(user: Dict[str, Any], document: Dict[str, Any]) -> bool:
        """
        Check if user has permission to access a document.
        
        Args:
            user: User information dict with groups
            document: Document metadata with permissions
            
        Returns:
            True if user has access, False otherwise
            
        Notes:
            This is a security-critical method. LLM cannot override these rules.
        """
        # Admins have access to everything
        if user.get("is_admin", False):
            return True
        
        doc_permissions = document.get("permissions", {})
        
        # Check department-level access
        user_department = user.get("department")
        allowed_departments = doc_permissions.get("departments", [])
        
        if user_department and user_department in allowed_departments:
            return True
        
        # Check group-level access
        user_groups = set(user.get("groups", []))
        allowed_groups = set(doc_permissions.get("groups", []))
        
        if user_groups & allowed_groups:
            return True
        
        # Check user-level access
        allowed_users = doc_permissions.get("users", [])
        if user.get("username") in allowed_users or user.get("email") in allowed_users:
            return True
        
        # Check if document owner
        if document.get("owner") == user.get("username"):
            return True
        
        return False
    
    @staticmethod
    def filter_documents_by_permission(user: Dict[str, Any], documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Filter documents based on user permissions.
        
        Args:
            user: User information dict
            documents: List of document metadata dicts
            
        Returns:
            Filtered list of documents user has access to
        """
        return [
            doc for doc in documents
            if PermissionManager.check_document_access(user, doc)
        ]


# Global instances
security_manager = SecurityManager()
ldap_authenticator = LDAPAuthenticator()
permission_manager = PermissionManager()

