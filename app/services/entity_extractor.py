"""
Entity extraction and relationship detection using NLP and LLM.
Extracts Projects, Documents, Systems, Employees, and Departments.
"""

import re
from typing import List, Dict, Any, Set, Tuple
import spacy
from openai import AsyncOpenAI
from opentelemetry import trace

from app.config import settings
from app.logging import logger

tracer = trace.get_tracer(__name__)


class EntityExtractor:
    """
    Extracts entities and relationships from document text.
    Uses both spaCy NER and LLM-based extraction for better accuracy.
    """
    
    def __init__(self):
        """Initialize entity extractor with spaCy model."""
        try:
            self.nlp = spacy.load("en_core_web_sm")
        except OSError:
            logger.warning("spaCy model not found. Run: python -m spacy download en_core_web_sm")
            self.nlp = None
        
        self.openai_client = AsyncOpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None
        
        # Entity type patterns
        self.project_patterns = [
            r"[Pp]roject\s+([A-Z][a-zA-Z0-9\s]+)",
            r"[Pp]roj\.\s+([A-Z][a-zA-Z0-9\s]+)",
        ]
        
        self.system_patterns = [
            r"([A-Z][a-zA-Z]+)\s+[Ss]ystem",
            r"([A-Z][a-zA-Z]+)\s+[Pp]latform",
            r"([A-Z][a-zA-Z]+)\s+[Aa]pplication",
        ]
        
    @tracer.start_as_current_span("entity.extract")
    async def extract_entities(self, text: str, document_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract entities and relationships from text.
        
        Args:
            text: Document text content
            document_metadata: Document metadata for context
            
        Returns:
            Dict containing:
                - entities: List of extracted entities with types
                - relationships: List of relationships between entities
                - summary: Brief summary of key entities
                
        Contract:
            Returns structured dict with entities, relationships, and summary.
            This is the single source of truth for entity extraction output.
        """
        entities = {
            "projects": set(),
            "systems": set(),
            "people": set(),
            "organizations": set(),
            "departments": set(),
            "documents": set(),
        }
        
        # Extract using spaCy
        if self.nlp:
            spacy_entities = self._extract_with_spacy(text)
            entities = self._merge_entities(entities, spacy_entities)
        
        # Extract using regex patterns
        pattern_entities = self._extract_with_patterns(text)
        entities = self._merge_entities(entities, pattern_entities)
        
        # Extract using LLM for better accuracy (if available)
        if self.openai_client:
            llm_entities = await self._extract_with_llm(text, document_metadata)
            entities = self._merge_entities(entities, llm_entities)
        
        # Detect relationships
        relationships = self._detect_relationships(text, entities)
        
        # Convert sets to lists for JSON serialization
        entities_list = {
            k: list(v) for k, v in entities.items()
        }
        
        return {
            "entities": entities_list,
            "relationships": relationships,
            "entity_count": sum(len(v) for v in entities.values()),
        }
    
    def _extract_with_spacy(self, text: str) -> Dict[str, Set[str]]:
        """Extract entities using spaCy NER."""
        entities = {
            "projects": set(),
            "systems": set(),
            "people": set(),
            "organizations": set(),
            "departments": set(),
            "documents": set(),
        }
        
        doc = self.nlp(text[:100000])  # Limit text length for processing
        
        for ent in doc.ents:
            if ent.label_ == "PERSON":
                entities["people"].add(ent.text)
            elif ent.label_ == "ORG":
                entities["organizations"].add(ent.text)
            elif ent.label_ == "PRODUCT":
                entities["systems"].add(ent.text)
        
        return entities
    
    def _extract_with_patterns(self, text: str) -> Dict[str, Set[str]]:
        """Extract entities using regex patterns."""
        entities = {
            "projects": set(),
            "systems": set(),
            "people": set(),
            "organizations": set(),
            "departments": set(),
            "documents": set(),
        }
        
        # Extract projects
        for pattern in self.project_patterns:
            matches = re.findall(pattern, text)
            entities["projects"].update(matches)
        
        # Extract systems
        for pattern in self.system_patterns:
            matches = re.findall(pattern, text)
            entities["systems"].update(matches)
        
        # Extract department names
        department_keywords = ["Finance", "Engineering", "HR", "Sales", "Marketing", "Operations"]
        for dept in department_keywords:
            if dept in text:
                entities["departments"].add(dept)
        
        return entities
    
    @tracer.start_as_current_span("entity.extract_llm")
    async def _extract_with_llm(self, text: str, document_metadata: Dict[str, Any]) -> Dict[str, Set[str]]:
        """
        Extract entities using LLM for better accuracy.
        
        Note: LLM suggestions are used for entity extraction but cannot override
        security logic or permission rules.
        """
        entities = {
            "projects": set(),
            "systems": set(),
            "people": set(),
            "organizations": set(),
            "departments": set(),
            "documents": set(),
        }
        
        try:
            # Truncate text to fit in prompt
            text_sample = text[:3000]
            
            prompt = f"""Extract entities from the following document text. Identify:
1. Projects (project names, initiatives)
2. Systems (software systems, platforms, applications)
3. People (names of individuals)
4. Organizations (company names, partner organizations)
5. Departments (organizational departments)
6. Referenced Documents (names of other documents mentioned)

Document metadata: {document_metadata.get('file_name', 'Unknown')}

Text:
{text_sample}

Return your response as a JSON object with keys: projects, systems, people, organizations, departments, documents.
Each value should be an array of strings. Only include entities you are confident about.
"""
            
            response = await self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are an expert at extracting structured entities from documents."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=800,
            )
            
            # Parse LLM response
            import json
            content = response.choices[0].message.content
            
            # Extract JSON from response (handle markdown code blocks)
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            
            llm_entities = json.loads(content.strip())
            
            # Convert to sets
            for key in entities.keys():
                if key in llm_entities and isinstance(llm_entities[key], list):
                    entities[key].update(llm_entities[key])
            
        except Exception as e:
            logger.warning(f"LLM entity extraction failed: {e}")
        
        return entities
    
    def _merge_entities(self, base: Dict[str, Set[str]], new: Dict[str, Set[str]]) -> Dict[str, Set[str]]:
        """Merge two entity dictionaries."""
        for key in base.keys():
            if key in new:
                base[key].update(new[key])
        return base
    
    def _detect_relationships(self, text: str, entities: Dict[str, Set[str]]) -> List[Dict[str, str]]:
        """
        Detect relationships between entities.
        
        Returns:
            List of relationship dicts with source, target, and type
        """
        relationships = []
        
        # Detect AUTHORED_BY relationships
        for person in entities["people"]:
            if any(keyword in text for keyword in ["authored by", "written by", "created by"]):
                relationships.append({
                    "source": "Document",
                    "target": person,
                    "type": "AUTHORED_BY",
                })
        
        # Detect BELONGS_TO relationships (projects to departments)
        for project in entities["projects"]:
            for dept in entities["departments"]:
                # Check if project and department appear near each other
                if project in text and dept in text:
                    relationships.append({
                        "source": project,
                        "target": dept,
                        "type": "BELONGS_TO",
                    })
        
        # Detect REFERENCES relationships
        for system in entities["systems"]:
            for doc in entities["documents"]:
                if system in text and doc in text:
                    relationships.append({
                        "source": "Document",
                        "target": system,
                        "type": "REFERENCES",
                    })
        
        # Detect DEPENDS_ON relationships
        dependency_keywords = ["depends on", "requires", "uses", "integrates with"]
        for keyword in dependency_keywords:
            if keyword in text.lower():
                # Extract potential dependencies
                for system1 in entities["systems"]:
                    for system2 in entities["systems"]:
                        if system1 != system2 and system1 in text and system2 in text:
                            relationships.append({
                                "source": system1,
                                "target": system2,
                                "type": "DEPENDS_ON",
                            })
        
        return relationships


# Global instance
entity_extractor = EntityExtractor()

