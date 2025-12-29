"""
Hybrid RAG Query Engine combining vector search, graph traversal, and LLM reasoning.
Implements multi-hop queries, dependency analysis, and context pruning.
"""

from typing import Dict, Any, List, Optional
from openai import AsyncOpenAI
from opentelemetry import trace

from app.config import settings
from app.logging import logger
from app.services.vector_store import vector_store
from app.services.knowledge_graph import knowledge_graph
from app.security import permission_manager

tracer = trace.get_tracer(__name__)


class HybridRAGEngine:
    """
    Hybrid RAG engine that combines:
    1. Vector search for semantic similarity
    2. Graph traversal for relationships and context
    3. Permission filtering at every step
    4. Context pruning to limit LLM input
    5. Multi-hop reasoning for complex queries
    """
    
    def __init__(self):
        self.openai_client = AsyncOpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None
        self.max_context_length = 8000  # tokens
        self.max_chunks_per_query = 10
        
    @tracer.start_as_current_span("rag.query")
    async def query(
        self,
        query_text: str,
        user: Dict[str, Any],
        query_type: str = "general",
        max_hops: int = 2,
    ) -> Dict[str, Any]:
        """
        Execute hybrid RAG query with reasoning.
        
        Args:
            query_text: Natural language query
            user: User information for permission filtering
            query_type: Type of query (general, dependency, multi_hop)
            max_hops: Maximum graph hops for relationship queries
            
        Returns:
            Dict containing:
                - answer: Generated answer
                - sources: Source documents used
                - reasoning: Reasoning steps taken
                - graph_context: Graph relationships found
                - confidence: Confidence score
                
        Contract:
            All document access is permission-filtered before LLM processing.
            Security rules cannot be overridden by LLM logic.
        """
        try:
            # Step 1: Vector search for semantically similar content
            vector_results = await self._vector_search_step(query_text, user)
            
            # Step 2: Graph reasoning for relationships and context
            graph_context = await self._graph_reasoning_step(query_text, user, max_hops)
            
            # Step 3: Permission filtering (security-critical)
            filtered_results = self._apply_permissions(vector_results, user)
            filtered_graph = self._filter_graph_by_permissions(graph_context, user)
            
            # Step 4: Context pruning to fit LLM limits
            pruned_context = self._prune_context(filtered_results, filtered_graph)
            
            # Step 5: Generate answer using LLM
            answer = await self._generate_answer(query_text, pruned_context)
            
            # Step 6: Extract sources and reasoning
            sources = self._extract_sources(filtered_results)
            reasoning_steps = self._build_reasoning_trace(vector_results, graph_context, filtered_results)
            
            return {
                "answer": answer,
                "sources": sources,
                "reasoning": reasoning_steps,
                "graph_context": filtered_graph,
                "confidence": self._calculate_confidence(filtered_results),
                "query_type": query_type,
                "hops_used": max_hops,
            }
            
        except Exception as e:
            logger.error(f"Error in hybrid RAG query: {e}")
            raise
    
    @tracer.start_as_current_span("rag.vector_search")
    async def _vector_search_step(self, query: str, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Perform vector search step.
        
        Args:
            query: Search query
            user: User information
            
        Returns:
            Vector search results
        """
        # Apply department filter if user is not admin
        filter_dept = None if user.get("is_admin") else user.get("department")
        
        results = vector_store.search(
            query=query,
            top_k=self.max_chunks_per_query,
            filter_department=filter_dept
        )
        
        logger.info(f"Vector search found {len(results)} results")
        return results
    
    @tracer.start_as_current_span("rag.graph_reasoning")
    async def _graph_reasoning_step(
        self,
        query: str,
        user: Dict[str, Any],
        max_hops: int
    ) -> Dict[str, Any]:
        """
        Perform graph reasoning to find relationships and context.
        
        Args:
            query: Search query
            user: User information
            max_hops: Maximum graph hops
            
        Returns:
            Graph context with relationships
        """
        graph_context = {
            "entities": [],
            "relationships": [],
            "paths": [],
        }
        
        # Extract potential entity names from query
        entity_keywords = self._extract_entity_keywords(query)
        
        # Search graph for matching entities
        for keyword in entity_keywords:
            entities = await knowledge_graph.search_entities(keyword)
            graph_context["entities"].extend(entities)
        
        # For each found entity, perform multi-hop traversal
        for entity in graph_context["entities"][:3]:  # Limit to top 3 entities
            entity_id = entity["id"]
            paths = await knowledge_graph.multi_hop_query(entity_id, max_hops)
            graph_context["paths"].extend(paths)
        
        logger.info(f"Graph reasoning found {len(graph_context['entities'])} entities")
        return graph_context
    
    def _extract_entity_keywords(self, query: str) -> List[str]:
        """Extract potential entity names from query."""
        # Simple keyword extraction (can be enhanced with NER)
        words = query.split()
        
        # Look for capitalized words and phrases
        keywords = []
        for word in words:
            if word[0].isupper() and len(word) > 3:
                keywords.append(word)
        
        return keywords[:5]  # Limit to top 5
    
    def _apply_permissions(
        self,
        results: List[Dict[str, Any]],
        user: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Apply permission filtering to search results.
        
        This is a security-critical method that enforces access control.
        
        Args:
            results: Search results
            user: User information
            
        Returns:
            Filtered results user has access to
        """
        filtered = []
        
        for result in results:
            # Create document dict for permission check
            document = {
                "owner": result.get("owner"),
                "department": result.get("department"),
                "permissions": result.get("permissions", {}),
            }
            
            # Check permissions
            if permission_manager.check_document_access(user, document):
                filtered.append(result)
            else:
                logger.debug(f"User denied access to document: {result.get('file_name')}")
        
        logger.info(f"Permission filtering: {len(results)} -> {len(filtered)} results")
        return filtered
    
    def _filter_graph_by_permissions(
        self,
        graph_context: Dict[str, Any],
        user: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Filter graph entities by user permissions."""
        user_department = user.get("department")
        is_admin = user.get("is_admin", False)
        
        if is_admin:
            return graph_context
        
        # Filter entities
        filtered_entities = []
        for entity in graph_context["entities"]:
            props = entity.get("properties", {})
            entity_dept = props.get("department")
            
            # Allow if no department restriction or matches user department
            if not entity_dept or entity_dept == user_department:
                filtered_entities.append(entity)
        
        return {
            "entities": filtered_entities,
            "relationships": graph_context["relationships"],
            "paths": graph_context["paths"],
        }
    
    @tracer.start_as_current_span("rag.context_pruning")
    def _prune_context(
        self,
        vector_results: List[Dict[str, Any]],
        graph_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Prune context to fit LLM token limits.
        
        Strategy:
        1. Prioritize by relevance score
        2. Deduplicate similar chunks
        3. Truncate long texts
        4. Limit total tokens
        
        Args:
            vector_results: Vector search results
            graph_context: Graph context
            
        Returns:
            Pruned context dict
        """
        # Sort by similarity score
        sorted_results = sorted(
            vector_results,
            key=lambda x: x.get("similarity_score", 0),
            reverse=True
        )
        
        # Deduplicate by document
        seen_docs = set()
        unique_results = []
        
        for result in sorted_results:
            doc_id = result.get("document_id")
            if doc_id not in seen_docs:
                seen_docs.add(doc_id)
                unique_results.append(result)
        
        # Limit number of chunks
        limited_results = unique_results[:self.max_chunks_per_query]
        
        # Truncate chunk texts to fit token budget
        pruned_results = []
        total_chars = 0
        max_chars = self.max_context_length * 4  # Rough estimate: 4 chars per token
        
        for result in limited_results:
            chunk_text = result.get("chunk_text", "")
            
            if total_chars + len(chunk_text) > max_chars:
                # Truncate to fit
                remaining = max_chars - total_chars
                chunk_text = chunk_text[:remaining]
            
            pruned_results.append({
                **result,
                "chunk_text": chunk_text,
            })
            
            total_chars += len(chunk_text)
            
            if total_chars >= max_chars:
                break
        
        logger.info(f"Context pruning: {len(vector_results)} -> {len(pruned_results)} chunks")
        
        return {
            "vector_results": pruned_results,
            "graph_context": graph_context,
        }
    
    @tracer.start_as_current_span("rag.generate_answer")
    async def _generate_answer(self, query: str, context: Dict[str, Any]) -> str:
        """
        Generate answer using LLM with provided context.
        
        Args:
            query: User query
            context: Pruned context from vector and graph search
            
        Returns:
            Generated answer
        """
        if not self.openai_client:
            logger.warning("OpenAI client not configured, returning search results only")
            return self._fallback_answer(context)
        
        # Build context string
        context_str = self._build_context_string(context)
        
        # Create prompt
        system_prompt = """You are an enterprise knowledge assistant. Answer questions based ONLY on the provided context.
If the context doesn't contain enough information, say so. Always cite your sources.
Be concise, clear, and professional."""
        
        user_prompt = f"""Context:
{context_str}

Question: {query}

Answer based on the context above. Include relevant source document names in your answer."""
        
        try:
            response = await self.openai_client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
            )
            
            answer = response.choices[0].message.content
            logger.info("Successfully generated LLM answer")
            return answer
            
        except Exception as e:
            logger.error(f"Error generating LLM answer: {e}")
            return self._fallback_answer(context)
    
    def _build_context_string(self, context: Dict[str, Any]) -> str:
        """Build context string from vector and graph results."""
        parts = []
        
        # Add vector search results
        for i, result in enumerate(context["vector_results"], 1):
            parts.append(f"[Source {i}: {result['file_name']}]")
            parts.append(result["chunk_text"])
            parts.append("")
        
        # Add graph context if available
        graph_ctx = context.get("graph_context", {})
        entities = graph_ctx.get("entities", [])
        
        if entities:
            parts.append("[Related Entities]")
            for entity in entities[:5]:
                labels = ", ".join(entity.get("labels", []))
                props = entity.get("properties", {})
                name = props.get("name", "Unknown")
                parts.append(f"- {labels}: {name}")
            parts.append("")
        
        return "\n".join(parts)
    
    def _fallback_answer(self, context: Dict[str, Any]) -> str:
        """Fallback answer when LLM is not available."""
        results = context["vector_results"]
        
        if not results:
            return "No relevant information found in the knowledge base."
        
        answer_parts = ["Based on the available documents:\n"]
        
        for i, result in enumerate(results[:3], 1):
            answer_parts.append(f"{i}. From '{result['file_name']}':")
            answer_parts.append(f"   {result['chunk_text'][:200]}...\n")
        
        return "\n".join(answer_parts)
    
    def _extract_sources(self, results: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """Extract source information from results."""
        sources = []
        seen = set()
        
        for result in results:
            file_path = result.get("file_path")
            if file_path and file_path not in seen:
                seen.add(file_path)
                sources.append({
                    "file_name": result.get("file_name"),
                    "file_path": file_path,
                    "department": result.get("department"),
                })
        
        return sources
    
    def _build_reasoning_trace(
        self,
        vector_results: List[Dict[str, Any]],
        graph_context: Dict[str, Any],
        filtered_results: List[Dict[str, Any]]
    ) -> List[str]:
        """Build reasoning trace showing processing steps."""
        steps = [
            f"1. Vector search found {len(vector_results)} semantically similar chunks",
            f"2. Graph search found {len(graph_context.get('entities', []))} related entities",
            f"3. Permission filtering reduced results to {len(filtered_results)} accessible items",
            f"4. Context pruning selected top {len(filtered_results)} most relevant chunks",
            "5. Generated answer using LLM with pruned context",
        ]
        return steps
    
    def _calculate_confidence(self, results: List[Dict[str, Any]]) -> float:
        """Calculate confidence score based on result quality."""
        if not results:
            return 0.0
        
        # Average similarity score
        avg_score = sum(r.get("similarity_score", 0) for r in results) / len(results)
        
        # Adjust based on number of sources
        source_factor = min(len(results) / 5.0, 1.0)
        
        confidence = avg_score * 0.7 + source_factor * 0.3
        return round(confidence, 2)
    
    @tracer.start_as_current_span("rag.dependency_analysis")
    async def dependency_analysis(
        self,
        entity_name: str,
        entity_type: str,
        user: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Analyze dependencies for an entity (impact analysis).
        
        Args:
            entity_name: Entity name
            entity_type: Entity type (Project, System, etc.)
            user: User information
            
        Returns:
            Dependency analysis results
        """
        try:
            # Get dependency tree from graph
            dep_tree = await knowledge_graph.find_dependencies(entity_name, entity_type)
            
            # Filter by permissions
            if not user.get("is_admin"):
                # Filter documents and entities by user department
                user_dept = user.get("department")
                
                filtered_docs = [
                    doc for doc in dep_tree.get("related_documents", [])
                    if doc.get("department") == user_dept or not doc.get("department")
                ]
                
                dep_tree["related_documents"] = filtered_docs
            
            # Calculate impact score
            impact_score = self._calculate_impact_score(dep_tree)
            
            return {
                "entity": dep_tree.get("entity"),
                "dependencies": dep_tree.get("dependencies", []),
                "references": dep_tree.get("references", []),
                "related_documents": dep_tree.get("related_documents", []),
                "impact_score": impact_score,
                "affected_count": len(dep_tree.get("dependencies", [])) + len(dep_tree.get("related_documents", [])),
            }
            
        except Exception as e:
            logger.error(f"Error in dependency analysis: {e}")
            raise
    
    def _calculate_impact_score(self, dep_tree: Dict[str, Any]) -> float:
        """Calculate impact score for dependency analysis."""
        deps_count = len(dep_tree.get("dependencies", []))
        docs_count = len(dep_tree.get("related_documents", []))
        refs_count = len(dep_tree.get("references", []))
        
        # Weighted score
        score = (deps_count * 0.5) + (docs_count * 0.3) + (refs_count * 0.2)
        
        # Normalize to 0-1
        normalized = min(score / 10.0, 1.0)
        
        return round(normalized, 2)


# Global instance
hybrid_rag_engine = HybridRAGEngine()

