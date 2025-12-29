"""
Configuration management for the Enterprise Knowledge Assistant.
Loads settings from environment variables with validation.
"""

import os
from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Application
    app_name: str = Field(default="Enterprise Knowledge Assistant")
    app_version: str = Field(default="1.0.0")
    environment: str = Field(default="development")
    is_debug: bool = Field(default=True, alias="DEBUG")
    log_level: str = Field(default="INFO")
    
    # API Configuration
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    api_workers: int = Field(default=4)
    allowed_origins: List[str] = Field(default=["http://localhost:3000", "http://localhost:8000"])
    
    # Security
    secret_key: str = Field(default="change-this-secret-key")
    access_token_expire_minutes: int = Field(default=30)
    algorithm: str = Field(default="HS256")
    
    # Neo4j Configuration
    neo4j_uri: str = Field(default="bolt://localhost:7687")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str = Field(default="password")
    neo4j_database: str = Field(default="neo4j")
    
    # Redis Configuration
    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    redis_db: int = Field(default=0)
    redis_password: Optional[str] = Field(default=None)
    
    # Celery Configuration
    celery_broker_url: str = Field(default="redis://localhost:6379/0")
    celery_result_backend: str = Field(default="redis://localhost:6379/0")
    
    # Vector Database
    vector_db_path: str = Field(default="./data/vector_db")
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
    embedding_dimension: int = Field(default=384)
    
    # LLM Configuration
    openai_api_key: str = Field(default="")
    llm_model: str = Field(default="gpt-4-turbo-preview")
    llm_temperature: float = Field(default=0.7)
    llm_max_tokens: int = Field(default=2000)
    
    # LDAP/Active Directory
    ldap_server: str = Field(default="ldap://localhost:389")
    ldap_base_dn: str = Field(default="dc=example,dc=com")
    ldap_bind_dn: str = Field(default="cn=admin,dc=example,dc=com")
    ldap_bind_password: str = Field(default="password")
    ldap_user_search_base: str = Field(default="ou=users,dc=example,dc=com")
    ldap_group_search_base: str = Field(default="ou=groups,dc=example,dc=com")
    
    # File Ingestion
    shared_drives_path: str = Field(default="./data/shared_drives")
    ingestion_batch_size: int = Field(default=100)
    ingestion_interval_seconds: int = Field(default=300)
    max_file_size_mb: int = Field(default=50)
    
    # Database
    database_url: str = Field(default="postgresql+asyncpg://postgres:postgres@localhost:5432/knowledge_assistant")
    
    # Monitoring
    prometheus_port: int = Field(default=9090)
    is_enable_metrics: bool = Field(default=True, alias="ENABLE_METRICS")
    
    # Logging
    log_file_path: str = Field(default="./logs/app.log")
    log_rotation_size: str = Field(default="10MB")
    log_retention_days: int = Field(default=30)
    
    # Apache Tika
    tika_server_url: str = Field(default="http://localhost:9998")
    
    class Config:
        env_file = ".env.dev"
        env_file_encoding = "utf-8"
        case_sensitive = False
        
        @classmethod
        def parse_env_var(cls, field_name: str, raw_val: str):
            if field_name == "allowed_origins":
                return [x.strip() for x in raw_val.split(",")]
            return raw_val


# Global settings instance
settings = Settings()

