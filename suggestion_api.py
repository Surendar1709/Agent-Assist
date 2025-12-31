from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any
import re
import time
import logging
import asyncio
from datetime import datetime

# Configure logging to write to file and console
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.FileHandler('chatbot_api_log.log', encoding='utf-8'),  # Write to file
        logging.StreamHandler()  # Also print to console
    ]
)
logger = logging.getLogger(__name__)

# Import functions from suggestion.py
from suggestion import (
    QUESTION_BANK,
    suggest_random_questions,
    detect_out_of_box_response,
    handle_out_of_box_question,
    detect_asked_question,
    extract_field_from_response
)

app = FastAPI(title="Home Loan Chatbot API - Question Based", version="3.0.0")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request/Response Models
class ChatRequest(BaseModel):
    call_id: str
    text: str  # Format: "Agent's Question? Customer's Response"

class ResponseData(BaseModel):
    extraction: Dict[str, Any] = {}  # ALL fields extracted so far
    suggestion: str = ""  # 3 random questions OR out-of-box response

class ChatResponse(BaseModel):
    response: ResponseData

# Session storage
sessions: Dict[str, 'ChatbotSession'] = {}

# Field name mapping to camelCase
FIELD_MAP = {
    "Bank": "bankName",
    "EMI": "EMI",
    "EMIs Paid": "emisPaid",
    "sanctionAmount": "sanctionAmount",
    "Outstanding": "outstandingAmount",
    "Tenure": "tenure",
    "ROI": "rateOfInterest",
    "Pincode": "propertyPincode",
    "Property Type": "propertyType",
    "Property Value": "propertyMarketValue",
    "Customer Name": "name",
    "DOB": "dateOfBirth",
    "Company": "companyName",
    "Salary": "salary",
    "Other Loan Status": "otherObligations",
    "Meeting Date": "meetingDate",
    "Meeting Time": "meetingTime",
    "CIBIL Score": "CIBILScore",
    "Customer Designation": "designation",
    # Co-Applicant fields (questions-only, no extraction)
    "Co-Applicant Designation": "coApplicantDesignation",
    "Co-Applicant Company": "coApplicantCompanyName",
    "Co-Applicant Salary": "coApplicantSalary",
    "Co-Applicant DOB": "coApplicantDOB",
    "Co-Applicant Relationship": "coApplicantRelationship",
    # Document fields (questions-only, no extraction)
    "Aadhar Card": "adharCard",
    "PAN Card": "panCard",
    "Salary Slip": "salarySlip",
    "Bank Statement": "bankStatement6Months",
    "Sale Deed Copy": "saleDeedCopy"
}

class ChatbotSession:
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.conversation_summary = {}
        self.asked_questions = set()
        self.current_extraction = {}
        self.is_complete = False  # Track if all questions are answered
        self.current_field_name = None  # Track current field being processed
        self.current_value = None  # Track current value being processed
        self.out_of_box_message = ""  # Track out-of-box responses
        self.conversation_history = []  # Store last 3 conversation turns
        
        # Initialize all fields
        for q in QUESTION_BANK:
            if q["field"] not in self.conversation_summary:
                self.conversation_summary[q["field"]] = {"raw": None, "parsed": None}
    
    def format_value_for_extraction(self, field_name: str, value: Any) -> str:
        """Format value for extraction response"""
        if isinstance(value, (int, float)):
            if field_name in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value"]:
                # Convert to lakhs
                lakhs = value / 100000
                if lakhs == int(lakhs):
                    return f"{int(lakhs)} lakhs"
                else:
                    return f"{lakhs:.2f} lakhs"
            elif field_name == "ROI":
                return f"{value}%"
            else:
                return str(value)
        return str(value)
    
    def generate_acknowledgment(self, field_name: str, value: Any) -> str:
        """Generate acknowledgment message for extracted field (matches CLI)"""
        if value == "N/A":
            return f"✓ Noted: {field_name} - Not Available"
        elif isinstance(value, (int, float)):
            if field_name in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value"]:
                return f"✓ Understood: {field_name} as ₹{value:,.0f}"
            elif field_name == "ROI":
                return f"✓ Understood: Interest Rate as {value}%"
            else:
                return f"✓ Understood: {field_name} as {value}"
        else:
            return f"✓ Understood: {field_name} as {value}"
    
    def get_all_extracted_fields(self) -> Dict[str, Any]:
        """Get ALL extracted fields in camelCase format (matches CLI display)"""
        all_fields = {}
        for key, val_dict in self.conversation_summary.items():
            parsed_val = val_dict.get("parsed")
            if parsed_val is not None and parsed_val != "N/A":
                camel_name = FIELD_MAP.get(key, key.replace(" ", ""))
                formatted_value = self.format_value_for_extraction(key, parsed_val)
                all_fields[camel_name] = formatted_value
        return all_fields
    
    def get_progress(self) -> str:
        """Get progress string (matches CLI)"""
        total_questions = len(QUESTION_BANK)
        answered = len(self.asked_questions)
        return f"{answered}/{total_questions} questions answered"
    
    def generate_suggestions(self) -> str:
        """Generate 3 random question suggestions"""
        suggestions = suggest_random_questions(
            self.asked_questions,
            self.conversation_summary,
            num_suggestions=3
        )
        
        if not suggestions:
            return ""
        
        # Format: "1: Question?<br>2: Question?<br>3: Question?"
        lines = [f"{idx}: {q['question']}" for idx, q in enumerate(suggestions, 1)]
        return "<br>".join(lines)
    
    def process_input(self, text: str) -> tuple:
        """
        Process conversational input: detects questions, runs LLM on history
        Returns: (success: bool, field_name: str, value: Any, out_of_box_msg: str)
        """
        # Add to conversation history (keep last 3)
        self.conversation_history.append(text)
        if len(self.conversation_history) > 3:
            self.conversation_history = self.conversation_history[-3:]
        
        # Reset tracking
        self.current_extraction = {}
        self.current_field_name = None
        self.current_value = None
        self.out_of_box_message = ""
        
        # Check for out-of-box response
        if detect_out_of_box_response(text):
            oob_message = handle_out_of_box_question(text)
            self.out_of_box_message = oob_message
            return False, None, None, oob_message
        
        # Detect ALL questions mentioned in the input and mark them as asked
        questions_found = []
        for q in QUESTION_BANK:
            # Check if question is mentioned in the text
            if detect_asked_question(text, [q]):
                if q["id"] not in self.asked_questions:
                    self.asked_questions.add(q["id"])
                    questions_found.append(q["field"])
                    logger.info(f"✓ Marked question as asked: {q['field']}")
        
        # Run LLM on conversation history to extract fields
        conversation_text = " ".join(self.conversation_history)
        
        # Get missing fields (exclude question_only types - no extraction for those)
        missing_fields = [q["field"] for q in QUESTION_BANK 
                         if self.conversation_summary[q["field"]].get("parsed") is None
                         and q.get("type") != "question_only"]
        
        if missing_fields:
            logger.info("🤖 Using LLM to extract fields from conversation history...")
            try:
                from suggestion import llm_extract_fields
                extracted = llm_extract_fields(conversation_text, missing_fields, self.conversation_summary)
                
                # Update conversation summary with extracted fields
                for field_name, value in extracted.items():
                    if value is not None:
                        self.conversation_summary[field_name] = {
                            "raw": conversation_text,
                            "parsed": value
                        }
                        logger.info(f"✓ LLM extracted: {field_name} = {value}")
                        
                        # Track last extracted field
                        self.current_field_name = field_name
                        self.current_value = value
            except Exception as e:
                logger.error(f"❌ LLM extraction failed: {e}")
        
        # Check if all done
        unanswered = [q for q in QUESTION_BANK 
                     if self.conversation_summary[q["field"]].get("parsed") is None]
        
        if not unanswered:
            self.is_complete = True
        
        # Return success if any field was extracted
        if self.current_field_name:
            return True, self.current_field_name, self.current_value, ""
        
        return False, None, None, ""
    
    def extract_with_llm_background(self, text: str, questions_found: list):
        """
        Run LLM extraction in BACKGROUND with validation (prevents hallucination)
        This runs asynchronously and doesn't block the API response
        Uses last 3 conversation inputs for better context
        """
        # Get missing fields (exclude question_only types)
        missing_fields = [q["field"] for q in QUESTION_BANK 
                         if self.conversation_summary[q["field"]].get("parsed") is None
                         and q.get("type") != "question_only"]
        
        # Build conversation text from last 3 inputs
        conversation_text = " ".join(self.conversation_history)
        
        # Only run LLM if input has substantial content
        if missing_fields and len(conversation_text.split()) > 3:
            logger.info("🤖 Running LLM extraction in background (using last 3 inputs)...")
            try:
                from suggestion import llm_extract_fields
                # Use last 3 conversation inputs for better context
                extracted = llm_extract_fields(conversation_text, missing_fields, self.conversation_summary)
                
                # Update conversation summary with extracted fields
                for field_name, value in extracted.items():
                    if value is not None:
                        # Validate: only accept if field keyword appears in conversation history
                        conv_lower = conversation_text.lower()
                        
                        # Check if field keyword appears in conversation
                        field_keywords = {
                            "Bank": ["bank"],
                            "EMI": ["emi", "installment"],
                            "Sanctioned Amount": ["sanction", "loan amount"],
                            "Outstanding": ["outstanding", "balance", "remaining"],
                            "Tenure": ["tenure", "period", "years"],
                            "ROI": ["interest", "roi", "rate"],
                            "Pincode": ["pincode", "pin code"],
                            "Property Type": ["property type", "apartment", "villa", "house"],
                            "Property Value": ["property value", "market value"],
                            "Customer Name": ["your name", "full name"],
                            "DOB": ["date of birth", "dob", "birth", "born"],
                            "Company": ["company", "employer", "working"],
                            "Salary": ["salary", "income"],
                            "EMIs Paid": ["emi", "paid", "already paid"],
                            "Other Loan Status": ["other loan", "existing loan", "obligation"],
                            "Meeting Date": ["meeting date", "suitable date", "appointment date"],
                            "Meeting Time": ["meeting time", "convenient time", "appointment time"],
                            "CIBIL Score": ["cibil", "credit score"],
                            "Customer Designation": ["designation", "job", "position"]
                        }
                        
                        keywords = field_keywords.get(field_name, [])
                        is_relevant = any(kw in conv_lower for kw in keywords)
                        
                        if is_relevant or field_name in questions_found:
                            self.conversation_summary[field_name] = {
                                "raw": conversation_text,
                                "parsed": value
                            }
                            logger.info(f"✓ LLM extracted: {field_name} = {value}")
                        else:
                            logger.warning(f"⚠️ Skipped hallucinated field: {field_name} (not mentioned in conversation)")
            except Exception as e:
                logger.error(f"❌ LLM extraction failed: {e}")
        
        # Check if all done
        unanswered = [q for q in QUESTION_BANK 
                     if self.conversation_summary[q["field"]].get("parsed") is None
                     and q.get("type") != "question_only"]
        
        if not unanswered:
            self.is_complete = True
            logger.info(f"✅ All questions answered for call_id: {self.call_id}. Session completed.")

# API Endpoints

@app.post("/api/AIsuggestion", response_model=ChatResponse)
async def chat(request: ChatRequest, background_tasks: BackgroundTasks):
    """
    Chat endpoint - Question-based workflow with ASYNC LLM extraction
    Format: "Agent's question? Customer's response"
    Example: "What is your bank name? HDFC"
    """
    # Start timing
    start_time = time.time()
    
    call_id = request.call_id
    
    # Log incoming request
    logger.info(f"📞 Call ID: {call_id} | Input: {request.text[:100] if request.text else '(empty)'}{'...' if request.text and len(request.text) > 100 else ''}")
    
    # Auto-create new session for new call_id
    if call_id not in sessions:
        session = ChatbotSession(call_id)
        sessions[call_id] = session
        logger.info(f"✨ New session created for call_id: {call_id}")
    else:
        session = sessions[call_id]

    print("-----------Input------------:", request.text)
    # If no input provided, return initial suggestions
    if not request.text or request.text.strip() == "":
        suggestions = session.generate_suggestions()
        
        # Calculate and log response time
        end_time = time.time()
        response_time = (end_time - start_time)
        logger.info(f"⚡ Response Time: {response_time:.6f}s")
        
        return ChatResponse(
            response=ResponseData(
                extraction=session.get_all_extracted_fields(),
                suggestion=suggestions
            )
        )
    
    # Add to conversation history
    session.conversation_history.append(request.text)
    if len(session.conversation_history) > 3:
        session.conversation_history = session.conversation_history[-3:]
    
    # Check for out-of-box response SYNCHRONOUSLY (fast!)
    out_of_box_msg = ""
    if detect_out_of_box_response(request.text):
        out_of_box_msg = handle_out_of_box_question(request.text)
    
    # Detect and mark questions SYNCHRONOUSLY (fast - < 10ms)
    questions_found = []
    for q in QUESTION_BANK:
        if detect_asked_question(request.text, [q]):
            if q["id"] not in session.asked_questions:
                session.asked_questions.add(q["id"])
                questions_found.append(q["field"])
                logger.info(f"✓ Marked question as asked: {q['field']}")
    
    # Run LLM extraction in BACKGROUND (doesn't block response!)
    background_tasks.add_task(session.extract_with_llm_background, request.text, questions_found)
    
    # Get current extracted fields (may not include latest extraction yet - that's OK!)
    extraction = session.get_all_extracted_fields()
    
    # Generate question suggestions IMMEDIATELY
    question_suggestions = session.generate_suggestions()
    
    # If there's an out-of-box response, prepend it to the suggestions
    if out_of_box_msg:
        suggestion = out_of_box_msg + "<br><br>" + question_suggestions
    else:
        suggestion = question_suggestions
    
    # Calculate and log response time (will be FAST since LLM runs in background)
    end_time = time.time()
    response_time = (end_time - start_time) 
    logger.info(f"⚡ Response Time: {response_time:.6f}s (LLM running in background)")
    
    return ChatResponse(
        response=ResponseData(
            extraction=extraction,
            suggestion=suggestion
        )
    )

@app.get("/session/{call_id}")
async def get_session(call_id: str):
    """Get session information"""
    if call_id not in sessions:
        return {"exists": False}
    
    session = sessions[call_id]
    
    return {
        "exists": True,
        "asked_questions_count": len(session.asked_questions),
        "total_questions": len(QUESTION_BANK),
        "conversation_summary": session.conversation_summary
    }

@app.delete("/session/{call_id}")
async def end_session(call_id: str):
    """End a session"""
    if call_id in sessions:
        del sessions[call_id]
        return {"message": "Session ended"}
    raise HTTPException(status_code=404, detail="Session not found")

@app.get("/health")
async def health():
    """Health check"""
    return {
        "status": "healthy",
        "active_sessions": len(sessions),
        "version": "3.0.0"
    }

@app.get("/")
async def root():
    """API info"""
    return {
        "name": "Home Loan Chatbot API - Question Based",
        "version": "3.0.0",
        "description": "Uses new question-based workflow with fuzzy question matching",
        "endpoints": {
            "POST /api/AIsuggestion": "Chat endpoint - auto-creates session for new call_id",
            "GET /session/{call_id}": "Get session info",
            "DELETE /session/{call_id}": "End session",
            "GET /health": "Health check"
        },
        "input_format": "Question? Answer (e.g., 'What is your bank name? HDFC')",
        "features": [
            "Auto-session creation for new call_id - no need to send 'start'",
            "Fuzzy question matching - works even if question not exact",
            "⚡ ASYNC LLM extraction - suggestions returned instantly without waiting",
            "✅ Hallucination prevention - keyword validation on extracted fields",
            "Automatic extraction tracking",
            "3 random question suggestions",
            "Out-of-box response detection",
            "Response time measurement in logs (< 100ms with async)"
        ]
    }

if __name__ == "__main__":
    import uvicorn
    logger.info("=" * 60)
    logger.info("🚀 Starting Home Loan Chatbot API v3.0.0 (With Conversation History)")
    logger.info("📝 Logs will be written to: chatbot_api_log.log")
    logger.info("🌐 Server: http://192.168.230.75:5006")
    logger.info("=" * 60)
    uvicorn.run(app, host="10.12.13.13", port=5006)
