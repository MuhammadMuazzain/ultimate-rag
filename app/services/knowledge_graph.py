"""
Knowledge Graph service using Neo4j.
Manages entities, relationships, and graph queries.
"""

from typing import List, Dict, Any, Optional
from neo4j import AsyncGraphDatabase, AsyncDriver
from opentelemetry import trace

from app.config import settings
from app.logging import logger

tracer = trace.get_tracer(__name__)


class KnowledgeGraph:
    """
    Manages knowledge graph in Neo4j.
    
    Entities: Projects, Documents, Systems, Employees, Departments
    Relationships: BELONGS_TO, AUTHORED_BY, REFERENCES, DEPENDS_ON
    """
    
    def __init__(self):
        self.driver: Optional[AsyncDriver] = None
        self.uri = settings.neo4j_uri
        self.user = settings.neo4j_user
        self.password = settings.neo4j_password
        self.database = settings.neo4j_database
        
    async def connect(self) -> None:
        """Establish connection to Neo4j."""
        if self.driver is None:
            self.driver = AsyncGraphDatabase.driver(
                self.uri,
                auth=(self.user, self.password)
            )
            logger.info("Connected to Neo4j")
            await self._create_constraints()
    
    async def close(self) -> None:
        """Close Neo4j connection."""
        if self.driver:
            await self.driver.close()
            logger.info("Neo4j connection closed")
    
    @tracer.start_as_current_span("graph.create_constraints")
    async def _create_constraints(self) -> None:
        """Create uniqueness constraints and indexes."""
        constraints = [
            "CREATE CONSTRAINT IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Project) REQUIRE p.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (s:System) REQUIRE s.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Employee) REQUIRE e.email IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (dept:Department) REQUIRE dept.name IS UNIQUE",
            "CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.department)",
            "CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.file_path)",
        ]
        
        async with self.driver.session(database=self.database) as session:
            for constraint in constraints:
                try:
                    await session.run(constraint)
                except Exception as e:
                    logger.warning(f"Constraint creation warning: {e}")
    
    @tracer.start_as_current_span("graph.add_document")
    async def add_document(self, document: Dict[str, Any], entities: Dict[str, List[str]]) -> str:
        """
        Add document node to graph with extracted entities.
        
        Args:
            document: Document metadata
            entities: Extracted entities from document
            
        Returns:
            Neo4j node ID
            
        Contract:
            Creates Document node and links to extracted entities.
            Returns node internal ID as string.
        """
        async with self.driver.session(database=self.database) as session:
            result = await session.execute_write(
                self._create_document_node,
                document,
                entities
            )
            return result
    
    @staticmethod
    async def _create_document_node(tx, document: Dict[str, Any], entities: Dict[str, List[str]]) -> str:
        """Transaction function to create document node."""
        # Create document node
        query = """
        MERGE (d:Document {id: $doc_id})
        SET d.file_name = $file_name,
            d.file_path = $file_path,
            d.file_type = $file_type,
            d.department = $department,
            d.owner = $owner,
            d.created_at = $created_at,
            d.updated_at = datetime()
        RETURN id(d) as node_id
        """
        
        result = await tx.run(query, {
            "doc_id": document["file_hash"],
            "file_name": document["file_name"],
            "file_path": document["file_path"],
            "file_type": document["file_type"],
            "department": document.get("department"),
            "owner": document.get("owner"),
            "created_at": document.get("metadata", {}).get("created_at"),
        })
        
        record = await result.single()
        node_id = record["node_id"]
        
        # Create department node and relationship
        if document.get("department"):
            await tx.run("""
                MERGE (dept:Department {name: $dept_name})
                WITH dept
                MATCH (d:Document {id: $doc_id})
                MERGE (d)-[:BELONGS_TO]->(dept)
            """, {
                "dept_name": document["department"],
                "doc_id": document["file_hash"],
            })
        
        # Create owner/employee node
        if document.get("owner"):
            await tx.run("""
                MERGE (e:Employee {username: $owner})
                WITH e
                MATCH (d:Document {id: $doc_id})
                MERGE (d)-[:AUTHORED_BY]->(e)
            """, {
                "owner": document["owner"],
                "doc_id": document["file_hash"],
            })
        
        # Create project nodes and relationships
        for project in entities.get("projects", []):
            await tx.run("""
                MERGE (p:Project {name: $project_name})
                WITH p
                MATCH (d:Document {id: $doc_id})
                MERGE (d)-[:REFERENCES]->(p)
            """, {
                "project_name": project,
                "doc_id": document["file_hash"],
            })
        
        # Create system nodes and relationships
        for system in entities.get("systems", []):
            await tx.run("""
                MERGE (s:System {name: $system_name})
                WITH s
                MATCH (d:Document {id: $doc_id})
                MERGE (d)-[:REFERENCES]->(s)
            """, {
                "system_name": system,
                "doc_id": document["file_hash"],
            })
        
        return str(node_id)
    
    @tracer.start_as_current_span("graph.add_relationships")
    async def add_relationships(self, relationships: List[Dict[str, str]]) -> None:
        """
        Add relationships between entities.
        
        Args:
            relationships: List of relationship dicts with source, target, type
        """
        async with self.driver.session(database=self.database) as session:
            for rel in relationships:
                await session.execute_write(
                    self._create_relationship,
                    rel
                )
    
    @staticmethod
    async def _create_relationship(tx, relationship: Dict[str, str]) -> None:
        """Transaction function to create relationship."""
        rel_type = relationship["type"]
        source = relationship["source"]
        target = relationship["target"]
        
        # Dynamic relationship creation based on type
        query = f"""
        MATCH (a) WHERE a.name = $source OR id(a) = $source
        MATCH (b) WHERE b.name = $target OR id(b) = $target
        MERGE (a)-[r:{rel_type}]->(b)
        RETURN r
        """
        
        await tx.run(query, {
            "source": source,
            "target": target,
        })
    
    @tracer.start_as_current_span("graph.multi_hop_query")
    async def multi_hop_query(self, start_entity: str, max_hops: int = 3) -> List[Dict[str, Any]]:
        """
        Perform multi-hop graph traversal.
        
        Args:
            start_entity: Starting entity name or ID
            max_hops: Maximum number of hops to traverse
            
        Returns:
            List of connected entities and relationships
        """
        async with self.driver.session(database=self.database) as session:
            result = await session.execute_read(
                self._multi_hop_traversal,
                start_entity,
                max_hops
            )
            return result
    
    @staticmethod
    async def _multi_hop_traversal(tx, start_entity: str, max_hops: int) -> List[Dict[str, Any]]:
        """Transaction function for multi-hop traversal."""
        query = """
        MATCH path = (start)-[*1..%d]-(connected)
        WHERE start.name = $entity OR id(start) = $entity
        RETURN path,
               [node in nodes(path) | {
                   id: id(node),
                   labels: labels(node),
                   properties: properties(node)
               }] as nodes,
               [rel in relationships(path) | {
                   type: type(rel),
                   properties: properties(rel)
               }] as relationships
        LIMIT 100
        """ % max_hops
        
        result = await tx.run(query, {"entity": start_entity})
        
        paths = []
        async for record in result:
            paths.append({
                "nodes": record["nodes"],
                "relationships": record["relationships"],
            })
        
        return paths
    
    @tracer.start_as_current_span("graph.find_dependencies")
    async def find_dependencies(self, entity_name: str, entity_type: str) -> Dict[str, Any]:
        """
        Find all dependencies for an entity (dependency analysis).
        
        Args:
            entity_name: Entity name
            entity_type: Entity type (Project, System, Document, etc.)
            
        Returns:
            Dependency tree with direct and indirect dependencies
        """
        async with self.driver.session(database=self.database) as session:
            result = await session.execute_read(
                self._find_dependencies_query,
                entity_name,
                entity_type
            )
            return result
    
    @staticmethod
    async def _find_dependencies_query(tx, entity_name: str, entity_type: str) -> Dict[str, Any]:
        """Transaction function for dependency analysis."""
        query = f"""
        MATCH (e:{entity_type} {{name: $name}})
        OPTIONAL MATCH (e)-[:DEPENDS_ON*]->(dep)
        OPTIONAL MATCH (e)-[:REFERENCES]->(ref)
        OPTIONAL MATCH (e)<-[:BELONGS_TO]-(doc:Document)
        RETURN e,
               collect(DISTINCT dep) as dependencies,
               collect(DISTINCT ref) as references,
               collect(DISTINCT doc) as related_documents
        """
        
        result = await tx.run(query, {"name": entity_name})
        record = await result.single()
        
        if not record:
            return {
                "entity": None,
                "dependencies": [],
                "references": [],
                "related_documents": [],
            }
        
        return {
            "entity": dict(record["e"]),
            "dependencies": [dict(d) for d in record["dependencies"]],
            "references": [dict(r) for r in record["references"]],
            "related_documents": [dict(doc) for doc in record["related_documents"]],
        }
    
    @tracer.start_as_current_span("graph.filter_by_permission")
    async def filter_by_permission(self, user: Dict[str, Any], entity_ids: List[str]) -> List[str]:
        """
        Filter entities based on user permissions.
        
        Args:
            user: User information with department and groups
            entity_ids: List of entity IDs to filter
            
        Returns:
            Filtered list of entity IDs user has access to
            
        Notes:
            This enforces permission rules at the graph level.
        """
        user_department = user.get("department")
        
        async with self.driver.session(database=self.database) as session:
            result = await session.execute_read(
                self._filter_by_permission_query,
                entity_ids,
                user_department
            )
            return result
    
    @staticmethod
    async def _filter_by_permission_query(tx, entity_ids: List[str], user_department: str) -> List[str]:
        """Transaction function for permission filtering."""
        query = """
        MATCH (e)
        WHERE id(e) IN $entity_ids
        AND (
            e.department = $user_department
            OR e.department IS NULL
            OR NOT EXISTS(e.department)
        )
        RETURN id(e) as entity_id
        """
        
        result = await tx.run(query, {
            "entity_ids": entity_ids,
            "user_department": user_department,
        })
        
        allowed_ids = []
        async for record in result:
            allowed_ids.append(record["entity_id"])
        
        return allowed_ids
    
    @tracer.start_as_current_span("graph.search_entities")
    async def search_entities(self, query: str, entity_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Search entities by name or properties.
        
        Args:
            query: Search query string
            entity_type: Optional entity type to filter
            
        Returns:
            List of matching entities
        """
        async with self.driver.session(database=self.database) as session:
            result = await session.execute_read(
                self._search_entities_query,
                query,
                entity_type
            )
            return result
    
    @staticmethod
    async def _search_entities_query(tx, query: str, entity_type: Optional[str]) -> List[Dict[str, Any]]:
        """Transaction function for entity search."""
        if entity_type:
            cypher_query = f"""
            MATCH (e:{entity_type})
            WHERE e.name CONTAINS $query
            RETURN id(e) as id, labels(e) as labels, properties(e) as properties
            LIMIT 50
            """
        else:
            cypher_query = """
            MATCH (e)
            WHERE e.name CONTAINS $query
            RETURN id(e) as id, labels(e) as labels, properties(e) as properties
            LIMIT 50
            """
        
        result = await tx.run(cypher_query, {"query": query})
        
        entities = []
        async for record in result:
            entities.append({
                "id": record["id"],
                "labels": record["labels"],
                "properties": record["properties"],
            })
        
        return entities


# Global instance
knowledge_graph = KnowledgeGraph()

