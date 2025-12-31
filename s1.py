import threading
import re
import time
import logging
import sys
import json
import os
from flask import Flask, request, jsonify


'packages   need to  download pip install flask langchain langchain-community langchain-google-genai langchain-core   pip install google-generativeai flask'
# --- Modern LangChain Imports ---
from langchain_google_genai import ChatGoogleGenerativeAI
try:
    from langchain.memory import ConversationBufferWindowMemory
except ImportError:
    from langchain_community.memory import ConversationBufferWindowMemory

from langchain_core.prompts import (
    ChatPromptTemplate,
    SystemMessagePromptTemplate,
    HumanMessagePromptTemplate,
)



# ----------------------------
# Logging Setup
# ----------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("Extractionlog.log", mode="a", encoding="utf-8")
    ],
)

# ----------------------------
# Global Variables
# ----------------------------
conversation_memories = {}
conversation_locks = {}
all_extracted_data = {}
master_lock = threading.Lock()

# ----------------------------
# Configuration
# ----------------------------
if "GOOGLE_API_KEY" not in os.environ:
    os.environ["GOOGLE_API_KEY"] = "AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk"
    # Abilash : AIzaSyCuykrEiP6eX8fnRpfXpuIC_sqDuKoHJa4
    # rutuja :
    # surendar:AIzaSyA9p2nRaFKmqJ1JJLt9dS8L2A4r3qbgd6E,AIzaSyBQtMH9l8aTv0LSoYFndPZ42FFAVSLa8N0
    # sanika : AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk
# ----------------------------
# Initialize Google Gemini LLM
# ----------------------------
logging.info("Initializing Google Gemini LLM...")

# working models :
# gemini-2.5-flash
# gemini-2.5-flash-lite
#gemini-pro
# gemini-2.5-pro
try:
    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash-lite",  # "gemini-2.5-flash","gemini-2.5-flash-lite","gemini-1.5-flash","gemini-1.5-pro"
        temperature=0,              #Use gemini 2.5 flash lite (fastest + highest free tier limit)Use gemini 2.5 flash for slightly better accuracyUse gemini 2.5 pro only for validation, not real-time
        max_output_tokens=8192,
        # model_kwargs={"response_mime_type": "application/json"} 
    )
    logging.info("Google Gemini LLM initialized successfully.")
except Exception as e:
    logging.critical(f"Failed to initialize Gemini: {e}")
    sys.exit(1)

# ----------------------------
# Prompt Templates (FIXED ESCAPING)
# ----------------------------
# NOTE: All JSON examples in the prompt below use {{ }} instead of { } 
# to prevent LangChain from treating them as variables.

extraction_rules = """### Role:
You are an expert AI that extracts loan-related information from customer messages.

### Task:
Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

### Special Rule: Exclude Internal Company Names
- Never extract **“Bajaj Housing Finance”**, **“Bajaj Finance”**, or **“Bajaj Finserv”** as the `bankName`. 
These belong to your organization (the agent’s side), not the customer. 

### Critical Rules:
1. Extract ONLY if the customer explicitly states a value.
2. You will receive 'Collected data so far'. Use this to avoid confusion.
3. Use history for context.
4. Do NOT assume, infer, or guess any information.
5. Match extracted values to the closest keyword from the list below.
6. If the customer mentions multiple values, keep the LATEST one.
7. If the message contains NO loan-related information, return an empty JSON object: {{}}
8. If the customer mentions age, map it to dateOfBirth, and vice-versa Do NOT calculate the year..
9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.
10.follow 12 hour time format only when return output in time .

### Keywords (Extract values for these ONLY): 
**Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
**Work Details**: companyName, designation, salary
**Personal Details**: name, dateOfBirth
**Property Details**: propertyMarketValue, propertyPincode, propertyLocation
**Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
**Meeting Details**: meetingDate, meetingTime

### Output Format:
A single, flat JSON object. Do NOT output "NONE".
If no data is found, output an empty JSON object: {{}}

### Examples:
Input: "I'm working in sumasoft my earning 50k my role is Automation Engineer"
Output:
{{
  "companyName": "sumasoft",
  "designation": "Automation Engineer",
  "salary": "50000"
}}

Input: "do you own any propety ? yes an Apartment, it's in Pune pincode is 643203 and value may be 2cr"
Output:
{{  
  "propertyLocation": "Pune",
  "propertyMarketValue": "20000000",
  "propertyPincode": "643203"
}}

Input: "How are you doing today?"
Output:
{{}}

### Important:
- Output ONLY the JSON object.
- Do NOT add explanations, notes, or extra text.
"""

human_message_extraction = '''
--- [Previous Conversation History] ---
{history}
--- [End of History] ---

Collected data so far: {collected_data}
Customer's LATEST message: {text_data}
'''

extraction_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(extraction_rules),
    HumanMessagePromptTemplate.from_template(human_message_extraction)
])

# ----------------------------
# Helper Functions
# ----------------------------
def clean_glued_text(text):
    if not text: return text
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
    return text

def clean_key(key):
    return re.sub(r"[^A-Za-z0-9]", "", key.strip())

def parse_amount(amount_str):
    if not isinstance(amount_str, str) or not amount_str.strip(): return None
    s = amount_str.lower().replace(",", "").strip()
    try:
        number_match = re.search(r"(\d+(\.\d+)?)", s)
        if not number_match: return None
        value = float(number_match.group(1))
        if 'cr' in s or 'crore' in s: return value * 10_000_000 
        elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
        elif 'k' in s or 'thousand' in s: return value * 1_000 
        return value
    except Exception: return None

# ----------------------------
# Memory Management
# ----------------------------

def get_memory_and_lock(conversation_id):
    with master_lock:
        if conversation_id not in conversation_memories:
            conversation_memories[conversation_id] = ConversationBufferWindowMemory(k=2)
            conversation_locks[conversation_id] = threading.Lock()
    return conversation_memories[conversation_id], conversation_locks[conversation_id]


# ----------------------------
# Extraction Logic
# ----------------------------
def extraction(conversation_id, text_data, memory):
    if conversation_id not in all_extracted_data:
        all_extracted_data[conversation_id] = {}
    current_data = all_extracted_data.get(conversation_id, {})

    past_conversation = memory.load_memory_variables({}).get("history", "")
    chain = extraction_prompt | llm
    
    llm_duration = 0
    try:
        logging.info(f"[EXTRACTION] Running for conversation {conversation_id}")
        
        # --- TIMER START ---
        start_t = time.time()
        
        result = chain.invoke({
            "history": past_conversation,
            "collected_data": json.dumps(current_data), 
            "text_data": text_data
        })
        
        # --- TIMER END ---
        end_t = time.time()
        llm_duration = end_t - start_t
        logging.info(f"[EXTRACTION] Gemini Latency: {llm_duration:.4f}s")

        raw_output = str(result.content).strip()
    except Exception as e:
        logging.exception(f"[EXTRACTION-ERROR] {e}")
        return {}, {}, llm_duration

    # Cleanup Markdown
    raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
    raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)

    if not raw_output.startswith("{") or not raw_output.endswith("}"):
        json_match = re.search(r"\{[\s\S]*\}", raw_output)
        raw_output = json_match.group(0) if json_match else "{}"

    raw_extracted = {}
    try:
        parsed_json = json.loads(raw_output)
        if parsed_json:
            raw_extracted = {
                clean_key(k): str(v).strip() 
                for k, v in parsed_json.items() 
                if str(v).strip().lower() not in ["none", "", "n/a"]
            }
    except json.JSONDecodeError:
        pass

    # Post-processing Pincode
    if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
        location_val = raw_extracted["propertyLocation"]
        pincode_match = re.search(r"\b(\d{6})\b", location_val)
        if pincode_match:
            pincode = pincode_match.group(1)
            raw_extracted["propertyPincode"] = pincode
            raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")

    # Document Inference
    doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
    if "documents" in raw_extracted or "all documents" in text_data.lower():
        for k in doc_keys:
            if k not in raw_extracted and k not in current_data:
                raw_extracted[k] = "Yes (Inferred)"

    # Validation
    validated = {}
    invalid_entries = {}
    
    raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
    raw_outstanding = raw_extracted.get("outstandingAmount", "")
    raw_emi = raw_extracted.get("EMI", "") 

    sanction_amount = parse_amount(raw_sanction)
    outstanding_amount = parse_amount(raw_outstanding)
    emi_amount = parse_amount(raw_emi) 

    for key, val in raw_extracted.items():
        cleaned_value = val.strip().strip('"')
        invalid = False

        # Regex Validation
        if key in ["companyName", "designation", "name", "bankName", "loanType", "propertyType", "propertyLocation", "propertyStatus", "employmentType", "otherObligations", "prepaymentHistory", "BankStatement6Months"]:
            invalid = not re.search(r"[A-Za-z0-9]", cleaned_value)
        elif key in ["sanctionAmount", "EMI", "tenure", "loanStartDate", "salary", "propertyMarketValue", "outstandingAmount"]:
            invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
            # Logic Checks
            if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
                 if outstanding_amount > sanction_amount: invalid = True
            if key == "EMI" and not invalid and sanction_amount and emi_amount:
                 if emi_amount > sanction_amount: invalid = True
        elif key == "rateOfInterest":
            match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
            if match and 0 < float(match.group(1)) <= 50: cleaned_value = match.group(1) 
            else: invalid = True
        elif key == "CIBILScore":
            match = re.search(r"\b(\d{3,4})\b", cleaned_value)
            if match and 300 <= int(match.group(1)) <= 900: cleaned_value = match.group(1)
            else: invalid = True
        elif key in ["dateOfBirth", "age"]:
            invalid = not re.search(r"(\d{2,4}|year|years|old|dec|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov)", cleaned_value.lower())
        elif key in ["propertyPincode", "pincode", "code"]:
            match = re.search(r"\b(\d{6})\b", cleaned_value)
            if match: cleaned_value = match.group(1) 
            else: invalid = True
        elif key in ["adharCard", "panCard", "salarySlip", "SaleDeedCopy"]:
            invalid = not re.search(r"[A-Za-z]", cleaned_value)
        elif key == "meetingDate":
            invalid = not re.search(r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|coming)", cleaned_value.lower())
        elif key == "meetingTime":
            invalid = not re.search(r"(\d|am|pm|noon|morning|afternoon|evening|night)", cleaned_value.lower())

        if not invalid:
            validated[key] = cleaned_value
        else:
            invalid_entries[key] = val

    all_extracted_data[conversation_id].update(validated)
    
    return all_extracted_data[conversation_id], invalid_entries, llm_duration

# ----------------------------
# Main Pipeline
# ----------------------------
def run_llm(conversation_id, text_data):
    text_data = clean_glued_text(text_data)
    memory, conversation_lock = get_memory_and_lock(conversation_id)

    with conversation_lock:
        # Perform Extraction
        extracted_data, invalid_data, duration = extraction(conversation_id, text_data, memory)
        
        # Save context
        memory.save_context({"agent_input": text_data}, {"ai_output": "Extraction processed"})

        # Prepare Result
        final_extraction = extracted_data.copy()
        final_extraction.update({key: "Invalid" for key in invalid_data.keys()})
        
        final_result = {
            "extraction": final_extraction,
            "meta": {
                "llm_response_time_seconds": round(duration, 4)
            }
        }
        
        print("\n--- RESULT ---")
        print(json.dumps(final_result, indent=2))
        return final_result

# ----------------------------
# Execution Entry Point
# ----------------------------

if __name__ == "__main__":
    print("=== AI Loan Extraction (CLI) ===")
    conversation_id = None 
    while True:
        try:
            text_data = input("\nCustomer message: ")
        except EOFError:
            break
        
        if not text_data.strip():
            print("Empty input.")
            continue

        if conversation_id is None:
            conversation_id = input("Enter Call ID: ").strip() or "cli_test"
            print(f"Using Call ID: {conversation_id}")
            
        # Run Pipeline
        run_llm(conversation_id, text_data)
        
        # Small sleep to respect free tier rate limits (15 RPM)
        time.sleep(1)


# app = Flask(__name__)

# @app.route("/api/AIsuggestion", methods=["POST"])
# def llama_response():
#     try:
#         data = request.get_json()
#         call_id = data.get("call_id")
#         input_text = data.get("text", "")
#         logging.info(f"API Recevied:{call_id},{input_text}")

#         if not call_id:
#             return jsonify({"error": "Missing call_id"}), 400
        
#         if input_text is None:
#             input_text = ""

#         start_time = time.time()
#         result = run_llm(call_id, input_text)
#         end_time = time.time()

#         logging.info(f"Ai Response for call_id={call_id}, duration={end_time-start_time:.2f}s")
#         return jsonify({"response": result})
#     except Exception as e:
#         logging.exception(f"[API-ERROR] {e}")
#         return jsonify({"error": str(e)}), 500

# if __name__ == "__main__":
#     app.run(host="192.168.230.75", port=5007, debug=True, threaded=True)



# import threading
# import re
# import time
# import logging
# import sys
# import json
# import os
# from flask import Flask, request, jsonify

# # --- Modern LangChain Imports ---
# from langchain_google_genai import ChatGoogleGenerativeAI
# try:
#     from langchain.memory import ConversationBufferWindowMemory
# except ImportError:
#     from langchain_community.memory import ConversationBufferWindowMemory

# from langchain_core.prompts import (
#     ChatPromptTemplate,
#     SystemMessagePromptTemplate,
#     HumanMessagePromptTemplate,
# )
# # --- Import Google Exceptions for Retry Logic ---
# from google.api_core.exceptions import ResourceExhausted, ServiceUnavailable

# # ----------------------------
# # Logging Setup
# # ----------------------------
# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s [%(levelname)s] %(message)s",
#     handlers=[
#         logging.StreamHandler(sys.stdout),
#         logging.FileHandler("Gemini_Extraction.log", mode="a", encoding="utf-8")
#     ],
# )

# # ----------------------------
# # Global Variables
# # ----------------------------
# conversation_memories = {}
# conversation_locks = {}
# all_extracted_data = {}
# master_lock = threading.Lock()

# # ----------------------------
# # Configuration
# # ----------------------------
# if "GOOGLE_API_KEY" not in os.environ:
#     os.environ["GOOGLE_API_KEY"] = "AIzaSyBPvh4SOKkoMXFSeWW55U39IU5uxMufG9Q"

# # ----------------------------
# # Initialize Google Gemini LLM
# # ----------------------------
# logging.info("Initializing Google Gemini LLM...")

# try:
#     llm = ChatGoogleGenerativeAI(
#         model="gemini-2.5-flash-lite", 
#         temperature=0,             
#         max_output_tokens=8192,
#         # Add retry directly to the LLM configuration if supported, 
#         # but manual logic below is safer for rate limits.
#         max_retries=1 
#     )
#     logging.info("Google Gemini LLM initialized successfully.")
# except Exception as e:
#     logging.critical(f"Failed to initialize Gemini: {e}")
#     sys.exit(1)

# # ----------------------------
# # Prompt Templates
# # ----------------------------
# extraction_rules = """### Role:
# You are an expert AI that extracts loan-related information from customer messages.

# ### Task:
# Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

# ### Special Rule: Exclude Internal Company Names
# - Never extract **“Bajaj Housing Finance”**, **“Bajaj Finance”**, or **“Bajaj Finserv”** as the `bankName`. 
# These belong to your organization (the agent’s side), not the customer. 

# ### Critical Rules:
# 1. Extract ONLY if the customer explicitly states a value.
# 2. You will receive 'Collected data so far'. Use this to avoid confusion.
# 3. Use history for context.
# 4. Do NOT assume, infer, or guess any information.
# 5. Match extracted values to the closest keyword from the list below.
# 6. If the customer mentions multiple values, keep the LATEST one.
# 7. If the message contains NO loan-related information, return an empty JSON object: {{}}
# 8. If the customer mentions age, map it to dateOfBirth, and vice-versa.
# 9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.

# ### Keywords (Extract values for these ONLY): 
# **Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
# **Work Details**: companyName, designation, salary
# **Personal Details**: name, dateOfBirth
# **Property Details**: propertyMarketValue, propertyPincode, propertyLocation
# **Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
# **Meeting Details**: meetingDate, meetingTime

# ### Output Format:
# A single, flat JSON object. Do NOT output "NONE".
# If no data is found, output an empty JSON object: {{}}

# ### Examples:
# Input: "I'm working in sumasoft my earning 50k my role is Automation Engineer"
# Output:
# {{
#   "companyName": "sumasoft",
#   "designation": "Automation Engineer",
#   "salary": "50000"
# }}

# Input: "do you own any propety ? yes an Apartment, it's in Pune pincode is 643203 and value may be 2cr"
# Output:
# {{  
#   "propertyLocation": "Pune",
#   "propertyMarketValue": "20000000",
#   "propertyPincode": "643203"
# }}

# Input: "How are you doing today?"
# Output:
# {{}}

# ### Important:
# - Output ONLY the JSON object.
# - Do NOT add explanations, notes, or extra text.
# """

# human_message_extraction = '''
# --- [Previous Conversation History] ---
# {history}
# --- [End of History] ---

# Collected data so far: {collected_data}
# Customer's LATEST message: {text_data}
# '''

# extraction_prompt = ChatPromptTemplate.from_messages([
#     SystemMessagePromptTemplate.from_template(extraction_rules),
#     HumanMessagePromptTemplate.from_template(human_message_extraction)
# ])

# # ----------------------------
# # Helper Functions
# # ----------------------------
# def clean_glued_text(text):
#     if not text: return text
#     text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
#     text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
#     return text

# def clean_key(key):
#     return re.sub(r"[^A-Za-z0-9]", "", key.strip())

# def parse_amount(amount_str):
#     if not isinstance(amount_str, str) or not amount_str.strip(): return None
#     s = amount_str.lower().replace(",", "").strip()
#     try:
#         number_match = re.search(r"(\d+(\.\d+)?)", s)
#         if not number_match: return None
#         value = float(number_match.group(1))
#         if 'cr' in s or 'crore' in s: return value * 10_000_000 
#         elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
#         elif 'k' in s or 'thousand' in s: return value * 1_000 
#         return value
#     except Exception: return None

# # ----------------------------
# # Memory Management
# # ----------------------------
# def get_memory_and_lock(conversation_id):
#     with master_lock:
#         if conversation_id not in conversation_memories:
#             conversation_memories[conversation_id] = ConversationBufferWindowMemory(k=2)
#             conversation_locks[conversation_id] = threading.Lock()
#     return conversation_memories[conversation_id], conversation_locks[conversation_id]

# # ----------------------------
# # Extraction Logic (UPDATED WITH RETRY)
# # ----------------------------
# def extraction(conversation_id, text_data, memory):
#     if conversation_id not in all_extracted_data:
#         all_extracted_data[conversation_id] = {}
#     current_data = all_extracted_data.get(conversation_id, {})

#     past_conversation = memory.load_memory_variables({}).get("history", "")
#     chain = extraction_prompt | llm
    
#     llm_duration = 0
#     raw_output = "{}"
    
#     # --- RETRY LOGIC START ---
#     max_retries = 3
#     base_delay = 5  # Seconds to wait before retrying
    
#     for attempt in range(max_retries + 1):
#         try:
#             logging.info(f"[EXTRACTION] Running for {conversation_id} (Attempt {attempt+1})")
            
#             # --- TIMER START ---
#             start_t = time.time()
            
#             result = chain.invoke({
#                 "history": past_conversation,
#                 "collected_data": json.dumps(current_data), 
#                 "text_data": text_data
#             })
            
#             # --- TIMER END ---
#             end_t = time.time()
#             llm_duration = end_t - start_t
#             logging.info(f"[EXTRACTION] Success! Latency: {llm_duration:.4f}s")
            
#             raw_output = str(result.content).strip()
#             break # Success - Exit the retry loop

#         except (ResourceExhausted, ServiceUnavailable) as e:
#             # Check if this was the last attempt
#             if attempt == max_retries:
#                 logging.error(f"[EXTRACTION-FAIL] Rate Limit Exceeded after {max_retries} retries: {e}")
#                 return {}, {}, 0 # Return empty to avoid crashing client
            
#             # Exponential Backoff: Wait 5s, then 10s, then 20s...
#             sleep_time = base_delay * (2 ** attempt)
#             logging.warning(f"[RATE-LIMIT] 429 Error. Cooling down for {sleep_time}s before retry...")
#             time.sleep(sleep_time)
            
#         except Exception as e:
#             logging.exception(f"[EXTRACTION-ERROR] Unexpected error: {e}")
#             return {}, {}, llm_duration
#     # --- RETRY LOGIC END ---

#     # Cleanup Markdown
#     raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
#     raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)

#     if not raw_output.startswith("{") or not raw_output.endswith("}"):
#         json_match = re.search(r"\{[\s\S]*\}", raw_output)
#         raw_output = json_match.group(0) if json_match else "{}"

#     raw_extracted = {}
#     try:
#         parsed_json = json.loads(raw_output)
#         if parsed_json:
#             raw_extracted = {
#                 clean_key(k): str(v).strip() 
#                 for k, v in parsed_json.items() 
#                 if str(v).strip().lower() not in ["none", "", "n/a"]
#             }
#     except json.JSONDecodeError:
#         pass

#     # Post-processing Pincode
#     if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
#         location_val = raw_extracted["propertyLocation"]
#         pincode_match = re.search(r"\b(\d{6})\b", location_val)
#         if pincode_match:
#             pincode = pincode_match.group(1)
#             raw_extracted["propertyPincode"] = pincode
#             raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")

#     # Document Inference
#     doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
#     if "documents" in raw_extracted or "all documents" in text_data.lower():
#         for k in doc_keys:
#             if k not in raw_extracted and k not in current_data:
#                 raw_extracted[k] = "Yes (Inferred)"

#     # Validation
#     validated = {}
#     invalid_entries = {}
    
#     raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
#     raw_outstanding = raw_extracted.get("outstandingAmount", "")
#     raw_emi = raw_extracted.get("EMI", "") 

#     sanction_amount = parse_amount(raw_sanction)
#     outstanding_amount = parse_amount(raw_outstanding)
#     emi_amount = parse_amount(raw_emi) 

#     for key, val in raw_extracted.items():
#         cleaned_value = val.strip().strip('"')
#         invalid = False

#         # Regex Validation
#         if key in ["companyName", "designation", "name", "bankName", "loanType", "propertyType", "propertyLocation", "propertyStatus", "employmentType", "otherObligations", "prepaymentHistory", "BankStatement6Months"]:
#             invalid = not re.search(r"[A-Za-z0-9]", cleaned_value)
#         elif key in ["sanctionAmount", "EMI", "tenure", "loanStartDate", "salary", "propertyMarketValue", "outstandingAmount"]:
#             invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
#             # Logic Checks
#             if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
#                  if outstanding_amount > sanction_amount: invalid = True
#             if key == "EMI" and not invalid and sanction_amount and emi_amount:
#                  if emi_amount > sanction_amount: invalid = True
#         elif key == "rateOfInterest":
#             match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
#             if match and 0 < float(match.group(1)) <= 50: cleaned_value = match.group(1) 
#             else: invalid = True
#         elif key == "CIBILScore":
#             match = re.search(r"\b(\d{3,4})\b", cleaned_value)
#             if match and 300 <= int(match.group(1)) <= 900: cleaned_value = match.group(1)
#             else: invalid = True
#         elif key in ["dateOfBirth", "age"]:
#             invalid = not re.search(r"(\d{2,4}|year|years|old|dec|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov)", cleaned_value.lower())
#         elif key in ["propertyPincode", "pincode", "code"]:
#             match = re.search(r"\b(\d{6})\b", cleaned_value)
#             if match: cleaned_value = match.group(1) 
#             else: invalid = True
#         elif key in ["adharCard", "panCard", "salarySlip", "SaleDeedCopy"]:
#             invalid = not re.search(r"[A-Za-z]", cleaned_value)
#         elif key == "meetingDate":
#             invalid = not re.search(r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|coming)", cleaned_value.lower())
#         elif key == "meetingTime":
#             invalid = not re.search(r"(\d|am|pm|noon|morning|afternoon|evening|night)", cleaned_value.lower())

#         if not invalid:
#             validated[key] = cleaned_value
#         else:
#             invalid_entries[key] = val

#     all_extracted_data[conversation_id].update(validated)
    
#     return all_extracted_data[conversation_id], invalid_entries, llm_duration

# # ----------------------------
# # Main Pipeline
# # ----------------------------
# def run_llm(conversation_id, text_data):
#     text_data = clean_glued_text(text_data)
#     memory, conversation_lock = get_memory_and_lock(conversation_id)

#     with conversation_lock:
#         # Perform Extraction
#         extracted_data, invalid_data, duration = extraction(conversation_id, text_data, memory)
        
#         # Save context
#         memory.save_context({"agent_input": text_data}, {"ai_output": "Extraction processed"})

#         # Prepare Result
#         final_extraction = extracted_data.copy()
#         final_extraction.update({key: "Invalid" for key in invalid_data.keys()})
        
#         final_result = {
#             "extraction": final_extraction,
#             "meta": {
#                 "llm_response_time_seconds": round(duration, 4)
#             }
#         }
        
#         print("\n--- RESULT ---")
#         print(json.dumps(final_result, indent=2))
#         return final_result

# # ----------------------------
# # Flask App
# # ----------------------------
# app = Flask(__name__)

# @app.route("/api/AIsuggestion", methods=["POST"])
# def llama_response():
#     try:
#         data = request.get_json()
#         call_id = data.get("call_id")
#         input_text = data.get("text", "")
#         logging.info(f"API Received: {call_id}, Input: {input_text}")

#         if not call_id:
#             return jsonify({"error": "Missing call_id"}), 400
        
#         if input_text is None:
#             input_text = ""

#         start_time = time.time()
#         result = run_llm(call_id, input_text)
#         end_time = time.time()

#         logging.info(f"Response Sent for {call_id} (Duration: {end_time-start_time:.2f}s)")
#         return jsonify({"response": result})
#     except Exception as e:
#         logging.exception(f"[API-ERROR] {e}")
#         return jsonify({"error": str(e)}), 500

# if __name__ == "__main__":
#     app.run(host="192.168.230.75", port=5007, debug=True, threaded=True)






import threading
import re
import time
import logging
import sys
import json
import os
from flask import Flask, request, jsonify


'packages  need to  download pip install flask langchain langchain-community langchain-google-genai langchain-core ,pip install google-generativeai flask'
# --- Modern LangChain Imports ---
from langchain_google_genai import ChatGoogleGenerativeAI
try:
    from langchain.memory import ConversationBufferWindowMemory
except ImportError:
    from langchain_community.memory import ConversationBufferWindowMemory

from langchain_core.prompts import (
    ChatPromptTemplate,
    SystemMessagePromptTemplate,
    HumanMessagePromptTemplate,
)



# ----------------------------
# Logging Setup
# ----------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("Gemini_Extraction.log", mode="a", encoding="utf-8")
    ],
)

# ----------------------------
# Global Variables
# ----------------------------
conversation_memories = {}
conversation_locks = {}
all_extracted_data = {}
master_lock = threading.Lock()

# ----------------------------
# Configuration
# ----------------------------
if "GOOGLE_API_KEY" not in os.environ:
    os.environ["GOOGLE_API_KEY"] = "AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk"
    # Abilash : AIzaSyCuykrEiP6eX8fnRpfXpuIC_sqDuKoHJa4
    # rutuja :
    # surendar:AIzaSyA9p2nRaFKmqJ1JJLt9dS8L2A4r3qbgd6E,AIzaSyBQtMH9l8aTv0LSoYFndPZ42FFAVSLa8N0
    # sanika : AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk
# ----------------------------
# Initialize Google Gemini LLM
# ----------------------------
logging.info("Initializing Google Gemini LLM...")

# working models :
# gemini-2.5-flash
# gemini-2.5-flash-lite
#gemini-pro
# gemini-2.5-pro
try:
    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash-lite",  # "gemini-2.5-flash","gemini-2.5-flash-lite","gemini-1.5-flash","gemini-1.5-pro"
        temperature=0,              #Use gemini 2.5 flash lite (fastest + highest free tier limit)Use gemini 2.5 flash for slightly better accuracyUse gemini 2.5 pro only for validation, not real-time
        max_output_tokens=8192,
        # model_kwargs={"response_mime_type": "application/json"} 
    )
    logging.info("Google Gemini LLM initialized successfully.")
except Exception as e:
    logging.critical(f"Failed to initialize Gemini: {e}")
    sys.exit(1)

# ----------------------------
# Prompt Templates (FIXED ESCAPING)
# ----------------------------
# NOTE: All JSON examples in the prompt below use {{ }} instead of { } 
# to prevent LangChain from treating them as variables.

extraction_rules = """### Role:
You are an expert AI that extracts loan-related information from customer messages.

### Task:
Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

### Special Rule: Exclude Internal Company Names
- Never extract **“Bajaj Housing Finance”**, **“Bajaj Finance”**,**"Bajaj Centralized team"** or **“Bajaj Finserv”** , as the `bankName`. 
These belong to your organization (the agent’s side), not the customer. 

### Critical Rules:
1. Extract ONLY if the customer explicitly states a value.
2. You will receive 'Collected data so far'. Use this to avoid confusion.
3. Use history for context.
4. Do NOT assume, infer, or guess any information.
5. Match extracted values to the closest keyword from the list below.
6. If the customer mentions multiple values, keep the LATEST one.
7. If the message contains NO loan-related information, return an empty JSON object: {{}}
8. If the customer mentions age, map it to dateOfBirth, and vice-versa Do NOT calculate the year..
9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.
10.follow 12 hour time format only when return output in time .

### Keywords (Extract values for these ONLY): 
**Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
**Work Details**: companyName, designation, salary
**Personal Details**: name, dateOfBirth
**Property Details**: propertyMarketValue, propertyPincode, propertyLocation
**Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
**Meeting Details**: meetingDate, meetingTime

### Output Format:
A single, flat JSON object. Do NOT output "NONE".
If no data is found, output an empty JSON object: {{}}

### Examples:
Input: "I'm working in sumasoft my earning 50k my role is Automation Engineer"
Output:
{{
  "companyName": "sumasoft",
  "designation": "Automation Engineer",
  "salary": "50000"
}}

Input: "do you own any propety ? yes an Apartment, it's in Pune pincode is 643203 and value may be 2cr"
Output:
{{  
  "propertyLocation": "Pune",
  "propertyMarketValue": "20000000",
  "propertyPincode": "643203"
}}

Input: "How are you doing today?"
Output:
{{}}

### Important:
- Output ONLY the JSON object.
- Do NOT add explanations, notes, or extra text.
"""

human_message_extraction = '''
--- [Previous Conversation History] ---
{history}
--- [End of History] ---

Collected data so far: {collected_data}
Customer's LATEST message: {text_data}
'''

extraction_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(extraction_rules),
    HumanMessagePromptTemplate.from_template(human_message_extraction)
])

# ----------------------------
# Helper Functions
# ----------------------------
def clean_glued_text(text):
    if not text: return text
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
    return text

def clean_key(key):
    return re.sub(r"[^A-Za-z0-9]", "", key.strip())

def parse_amount(amount_str):
    if not isinstance(amount_str, str) or not amount_str.strip(): return None
    s = amount_str.lower().replace(",", "").strip()
    try:
        number_match = re.search(r"(\d+(\.\d+)?)", s)
        if not number_match: return None
        value = float(number_match.group(1))
        if 'cr' in s or 'crore' in s: return value * 10_000_000 
        elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
        elif 'k' in s or 'thousand' in s: return value * 1_000 
        return value
    except Exception: return None

# ----------------------------
# Memory Management
# ----------------------------

def get_memory_and_lock(conversation_id):
    with master_lock:
        if conversation_id not in conversation_memories:
            conversation_memories[conversation_id] = ConversationBufferWindowMemory(k=2)
            conversation_locks[conversation_id] = threading.Lock()
    return conversation_memories[conversation_id], conversation_locks[conversation_id]


# ----------------------------
# Extraction Logic
# ----------------------------
def extraction(conversation_id, text_data, memory):
    if conversation_id not in all_extracted_data:
        all_extracted_data[conversation_id] = {}
    current_data = all_extracted_data.get(conversation_id, {})

    past_conversation = memory.load_memory_variables({}).get("history", "")
    chain = extraction_prompt | llm
    
    llm_duration = 0
    try:
        logging.info(f"[EXTRACTION] Running for conversation {conversation_id}")
        
        # --- TIMER START ---
        start_t = time.time()
        
        result = chain.invoke({
            "history": past_conversation,
            "collected_data": json.dumps(current_data), 
            "text_data": text_data
        })
        
        # --- TIMER END ---
        end_t = time.time()
        llm_duration = end_t - start_t
        logging.info(f"[EXTRACTION] Gemini Latency: {llm_duration:.4f}s")

        raw_output = str(result.content).strip()
    except Exception as e:
        logging.exception(f"[EXTRACTION-ERROR] {e}")
        return {}, {}, llm_duration

    # Cleanup Markdown
    raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
    raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)

    if not raw_output.startswith("{") or not raw_output.endswith("}"):
        json_match = re.search(r"\{[\s\S]*\}", raw_output)
        raw_output = json_match.group(0) if json_match else "{}"

    raw_extracted = {}
    try:
        parsed_json = json.loads(raw_output)
        if parsed_json:
            raw_extracted = {
                clean_key(k): str(v).strip() 
                for k, v in parsed_json.items() 
                if str(v).strip().lower() not in ["none", "", "n/a"]
            }
    except json.JSONDecodeError:
        pass

    # Post-processing Pincode
    if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
        location_val = raw_extracted["propertyLocation"]
        pincode_match = re.search(r"\b(\d{6})\b", location_val)
        if pincode_match:
            pincode = pincode_match.group(1)
            raw_extracted["propertyPincode"] = pincode
            raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")

    # Document Inference
    doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
    if "documents" in raw_extracted or "all documents" in text_data.lower():
        for k in doc_keys:
            if k not in raw_extracted and k not in current_data:
                raw_extracted[k] = "Yes (Inferred)"

    # Validation
    validated = {}
    invalid_entries = {}
    
    raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
    raw_outstanding = raw_extracted.get("outstandingAmount", "")
    raw_emi = raw_extracted.get("EMI", "") 

    sanction_amount = parse_amount(raw_sanction)
    outstanding_amount = parse_amount(raw_outstanding)
    emi_amount = parse_amount(raw_emi) 

    for key, val in raw_extracted.items():
        cleaned_value = val.strip().strip('"')
        invalid = False

        # Regex Validation
        if key in ["companyName", "designation", "name", "bankName", "loanType", "propertyType", "propertyLocation", "propertyStatus", "employmentType", "otherObligations", "prepaymentHistory", "BankStatement6Months"]:
            invalid = not re.search(r"[A-Za-z0-9]", cleaned_value)
        elif key in ["sanctionAmount", "EMI", "tenure", "loanStartDate", "salary", "propertyMarketValue", "outstandingAmount"]:
            invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
            # Logic Checks
            if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
                 if outstanding_amount > sanction_amount: invalid = True
            if key == "EMI" and not invalid and sanction_amount and emi_amount:
                 if emi_amount > sanction_amount: invalid = True
        elif key == "rateOfInterest":
            match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
            if match and 0 < float(match.group(1)) <= 50: cleaned_value = match.group(1) 
            else: invalid = True
        elif key == "CIBILScore":
            match = re.search(r"\b(\d{3,4})\b", cleaned_value)
            if match and 300 <= int(match.group(1)) <= 900: cleaned_value = match.group(1)
            else: invalid = True
        elif key in ["dateOfBirth", "age"]:
            invalid = not re.search(r"(\d{2,4}|year|years|old|dec|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov)", cleaned_value.lower())
        elif key in ["propertyPincode", "pincode", "code"]:
            match = re.search(r"\b(\d{6})\b", cleaned_value)
            if match: cleaned_value = match.group(1) 
            else: invalid = True
        elif key in ["adharCard", "panCard", "salarySlip", "SaleDeedCopy"]:
            invalid = not re.search(r"[A-Za-z]", cleaned_value)
        elif key == "meetingDate":
            invalid = not re.search(r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|coming)", cleaned_value.lower())
        elif key == "meetingTime":
            invalid = not re.search(r"(\d|am|pm|noon|morning|afternoon|evening|night)", cleaned_value.lower())

        if not invalid:
            validated[key] = cleaned_value
        else:
            invalid_entries[key] = val

    all_extracted_data[conversation_id].update(validated)
    
    return all_extracted_data[conversation_id], invalid_entries, llm_duration

# ----------------------------
# Main Pipeline
# ----------------------------
def run_llm(conversation_id, text_data):
    text_data = clean_glued_text(text_data)
    memory, conversation_lock = get_memory_and_lock(conversation_id)

    with conversation_lock:
        # Perform Extraction
        extracted_data, invalid_data, duration = extraction(conversation_id, text_data, memory)
        
        # Save context
        memory.save_context({"agent_input": text_data}, {"ai_output": "Extraction processed"})

        # Prepare Result
        final_extraction = extracted_data.copy()
        final_extraction.update({key: "Invalid" for key in invalid_data.keys()})
        
        final_result = {
            "extraction": final_extraction,
            "meta": {
                "llm_response_time_seconds": round(duration, 4)
            }
        }
        
        result_json_string = json.dumps(final_result, indent=2)
        
        # Log to file
        logging.info(f"Generated Output for {conversation_id}:\n{result_json_string}")
        
      
        print("\n--- RESULT ---")
        print(result_json_string)      
        return final_result

# ----------------------------
# Execution Entry Point
# ----------------------------

if __name__ == "__main__":
    print("=== AI Loan Extraction (CLI) ===")
    conversation_id = None 
    while True:
        try:
            text_data = input("\nCustomer message: ")
        except EOFError:
            break
        
        if not text_data.strip():
            print("Empty input.")
            continue

        # --- NEW CODE START ---
        # Explicitly log the user input so it appears in the file
        logging.info(f"CLI User Input: {text_data}") 
        # --- NEW CODE END ---

        if conversation_id is None:
            conversation_id = input("Enter Call ID: ").strip() or "cli_test"
            print(f"Using Call ID: {conversation_id}")
            
        # Run Pipeline
        run_llm(conversation_id, text_data)
        
        # Small sleep to respect free tier rate limits (15 RPM)
        time.sleep(1)

# app = Flask(__name__)

# @app.route("/api/AIsuggestion", methods=["POST"])
# def llama_response():
#     try:
#         data = request.get_json()
#         call_id = data.get("call_id")
#         input_text = data.get("text", "")
#         logging.info(f"API Recevied:{call_id},{input_text}")

#         if not call_id:
#             return jsonify({"error": "Missing call_id"}), 400
        
#         if input_text is None:
#             input_text = ""

#         start_time = time.time()
#         result = run_llm(call_id, input_text)
#         end_time = time.time()

#         logging.info(f"Ai Response for call_id={call_id}, duration={end_time-start_time:.2f}s")
#         return jsonify({"response": result})
#     except Exception as e:
#         logging.exception(f"[API-ERROR] {e}")
#         return jsonify({"error": str(e)}), 500

# if __name__ == "__main__":
#     app.run(host="192.168.230.75", port=5007, debug=True, threaded=True)



# import threading
# import re
# import time
# import logging
# import sys
# import json
# import os
# from flask import Flask, request, jsonify

# # --- Modern LangChain Imports ---
# from langchain_google_genai import ChatGoogleGenerativeAI
# try:
#     from langchain.memory import ConversationBufferWindowMemory
# except ImportError:
#     from langchain_community.memory import ConversationBufferWindowMemory

# from langchain_core.prompts import (
#     ChatPromptTemplate,
#     SystemMessagePromptTemplate,
#     HumanMessagePromptTemplate,
# )
# # --- Import Google Exceptions for Retry Logic ---
# from google.api_core.exceptions import ResourceExhausted, ServiceUnavailable

# # ----------------------------
# # Logging Setup
# # ----------------------------
# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s [%(levelname)s] %(message)s",
#     handlers=[
#         logging.StreamHandler(sys.stdout),
#         logging.FileHandler("Gemini_Extraction.log", mode="a", encoding="utf-8")
#     ],
# )

# # ----------------------------
# # Global Variables
# # ----------------------------
# conversation_memories = {}
# conversation_locks = {}
# all_extracted_data = {}
# master_lock = threading.Lock()

# # ----------------------------
# # Configuration
# # ----------------------------
# if "GOOGLE_API_KEY" not in os.environ:
#     os.environ["GOOGLE_API_KEY"] = "AIzaSyBPvh4SOKkoMXFSeWW55U39IU5uxMufG9Q"

# # ----------------------------
# # Initialize Google Gemini LLM
# # ----------------------------
# logging.info("Initializing Google Gemini LLM...")

# try:
#     llm = ChatGoogleGenerativeAI(
#         model="gemini-2.5-flash-lite", 
#         temperature=0,             
#         max_output_tokens=8192,
#         # Add retry directly to the LLM configuration if supported, 
#         # but manual logic below is safer for rate limits.
#         max_retries=1 
#     )
#     logging.info("Google Gemini LLM initialized successfully.")
# except Exception as e:
#     logging.critical(f"Failed to initialize Gemini: {e}")
#     sys.exit(1)

# # ----------------------------
# # Prompt Templates
# # ----------------------------
# extraction_rules = """### Role:
# You are an expert AI that extracts loan-related information from customer messages.

# ### Task:
# Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

# ### Special Rule: Exclude Internal Company Names
# - Never extract **“Bajaj Housing Finance”**, **“Bajaj Finance”**, or **“Bajaj Finserv”** as the `bankName`. 
# These belong to your organization (the agent’s side), not the customer. 

# ### Critical Rules:
# 1. Extract ONLY if the customer explicitly states a value.
# 2. You will receive 'Collected data so far'. Use this to avoid confusion.
# 3. Use history for context.
# 4. Do NOT assume, infer, or guess any information.
# 5. Match extracted values to the closest keyword from the list below.
# 6. If the customer mentions multiple values, keep the LATEST one.
# 7. If the message contains NO loan-related information, return an empty JSON object: {{}}
# 8. If the customer mentions age, map it to dateOfBirth, and vice-versa.
# 9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.

# ### Keywords (Extract values for these ONLY): 
# **Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
# **Work Details**: companyName, designation, salary
# **Personal Details**: name, dateOfBirth
# **Property Details**: propertyMarketValue, propertyPincode, propertyLocation
# **Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
# **Meeting Details**: meetingDate, meetingTime

# ### Output Format:
# A single, flat JSON object. Do NOT output "NONE".
# If no data is found, output an empty JSON object: {{}}

# ### Examples:
# Input: "I'm working in sumasoft my earning 50k my role is Automation Engineer"
# Output:
# {{
#   "companyName": "sumasoft",
#   "designation": "Automation Engineer",
#   "salary": "50000"
# }}

# Input: "do you own any propety ? yes an Apartment, it's in Pune pincode is 643203 and value may be 2cr"
# Output:
# {{  
#   "propertyLocation": "Pune",
#   "propertyMarketValue": "20000000",
#   "propertyPincode": "643203"
# }}

# Input: "How are you doing today?"
# Output:
# {{}}

# ### Important:
# - Output ONLY the JSON object.
# - Do NOT add explanations, notes, or extra text.
# """

# human_message_extraction = '''
# --- [Previous Conversation History] ---
# {history}
# --- [End of History] ---

# Collected data so far: {collected_data}
# Customer's LATEST message: {text_data}
# '''

# extraction_prompt = ChatPromptTemplate.from_messages([
#     SystemMessagePromptTemplate.from_template(extraction_rules),
#     HumanMessagePromptTemplate.from_template(human_message_extraction)
# ])

# # ----------------------------
# # Helper Functions
# # ----------------------------
# def clean_glued_text(text):
#     if not text: return text
#     text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
#     text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
#     return text

# def clean_key(key):
#     return re.sub(r"[^A-Za-z0-9]", "", key.strip())

# def parse_amount(amount_str):
#     if not isinstance(amount_str, str) or not amount_str.strip(): return None
#     s = amount_str.lower().replace(",", "").strip()
#     try:
#         number_match = re.search(r"(\d+(\.\d+)?)", s)
#         if not number_match: return None
#         value = float(number_match.group(1))
#         if 'cr' in s or 'crore' in s: return value * 10_000_000 
#         elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
#         elif 'k' in s or 'thousand' in s: return value * 1_000 
#         return value
#     except Exception: return None

# # ----------------------------
# # Memory Management
# # ----------------------------
# def get_memory_and_lock(conversation_id):
#     with master_lock:
#         if conversation_id not in conversation_memories:
#             conversation_memories[conversation_id] = ConversationBufferWindowMemory(k=2)
#             conversation_locks[conversation_id] = threading.Lock()
#     return conversation_memories[conversation_id], conversation_locks[conversation_id]

# # ----------------------------
# # Extraction Logic (UPDATED WITH RETRY)
# # ----------------------------
# def extraction(conversation_id, text_data, memory):
#     if conversation_id not in all_extracted_data:
#         all_extracted_data[conversation_id] = {}
#     current_data = all_extracted_data.get(conversation_id, {})

#     past_conversation = memory.load_memory_variables({}).get("history", "")
#     chain = extraction_prompt | llm
    
#     llm_duration = 0
#     raw_output = "{}"
    
#     # --- RETRY LOGIC START ---
#     max_retries = 3
#     base_delay = 5  # Seconds to wait before retrying
    
#     for attempt in range(max_retries + 1):
#         try:
#             logging.info(f"[EXTRACTION] Running for {conversation_id} (Attempt {attempt+1})")
            
#             # --- TIMER START ---
#             start_t = time.time()
            
#             result = chain.invoke({
#                 "history": past_conversation,
#                 "collected_data": json.dumps(current_data), 
#                 "text_data": text_data
#             })
            
#             # --- TIMER END ---
#             end_t = time.time()
#             llm_duration = end_t - start_t
#             logging.info(f"[EXTRACTION] Success! Latency: {llm_duration:.4f}s")
            
#             raw_output = str(result.content).strip()
#             break # Success - Exit the retry loop

#         except (ResourceExhausted, ServiceUnavailable) as e:
#             # Check if this was the last attempt
#             if attempt == max_retries:
#                 logging.error(f"[EXTRACTION-FAIL] Rate Limit Exceeded after {max_retries} retries: {e}")
#                 return {}, {}, 0 # Return empty to avoid crashing client
            
#             # Exponential Backoff: Wait 5s, then 10s, then 20s...
#             sleep_time = base_delay * (2 ** attempt)
#             logging.warning(f"[RATE-LIMIT] 429 Error. Cooling down for {sleep_time}s before retry...")
#             time.sleep(sleep_time)
            
#         except Exception as e:
#             logging.exception(f"[EXTRACTION-ERROR] Unexpected error: {e}")
#             return {}, {}, llm_duration
#     # --- RETRY LOGIC END ---

#     # Cleanup Markdown
#     raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
#     raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)

#     if not raw_output.startswith("{") or not raw_output.endswith("}"):
#         json_match = re.search(r"\{[\s\S]*\}", raw_output)
#         raw_output = json_match.group(0) if json_match else "{}"

#     raw_extracted = {}
#     try:
#         parsed_json = json.loads(raw_output)
#         if parsed_json:
#             raw_extracted = {
#                 clean_key(k): str(v).strip() 
#                 for k, v in parsed_json.items() 
#                 if str(v).strip().lower() not in ["none", "", "n/a"]
#             }
#     except json.JSONDecodeError:
#         pass

#     # Post-processing Pincode
#     if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
#         location_val = raw_extracted["propertyLocation"]
#         pincode_match = re.search(r"\b(\d{6})\b", location_val)
#         if pincode_match:
#             pincode = pincode_match.group(1)
#             raw_extracted["propertyPincode"] = pincode
#             raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")

#     # Document Inference
#     doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
#     if "documents" in raw_extracted or "all documents" in text_data.lower():
#         for k in doc_keys:
#             if k not in raw_extracted and k not in current_data:
#                 raw_extracted[k] = "Yes (Inferred)"

#     # Validation
#     validated = {}
#     invalid_entries = {}
    
#     raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
#     raw_outstanding = raw_extracted.get("outstandingAmount", "")
#     raw_emi = raw_extracted.get("EMI", "") 

#     sanction_amount = parse_amount(raw_sanction)
#     outstanding_amount = parse_amount(raw_outstanding)
#     emi_amount = parse_amount(raw_emi) 

#     for key, val in raw_extracted.items():
#         cleaned_value = val.strip().strip('"')
#         invalid = False

#         # Regex Validation
#         if key in ["companyName", "designation", "name", "bankName", "loanType", "propertyType", "propertyLocation", "propertyStatus", "employmentType", "otherObligations", "prepaymentHistory", "BankStatement6Months"]:
#             invalid = not re.search(r"[A-Za-z0-9]", cleaned_value)
#         elif key in ["sanctionAmount", "EMI", "tenure", "loanStartDate", "salary", "propertyMarketValue", "outstandingAmount"]:
#             invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
#             # Logic Checks
#             if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
#                  if outstanding_amount > sanction_amount: invalid = True
#             if key == "EMI" and not invalid and sanction_amount and emi_amount:
#                  if emi_amount > sanction_amount: invalid = True
#         elif key == "rateOfInterest":
#             match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
#             if match and 0 < float(match.group(1)) <= 50: cleaned_value = match.group(1) 
#             else: invalid = True
#         elif key == "CIBILScore":
#             match = re.search(r"\b(\d{3,4})\b", cleaned_value)
#             if match and 300 <= int(match.group(1)) <= 900: cleaned_value = match.group(1)
#             else: invalid = True
#         elif key in ["dateOfBirth", "age"]:
#             invalid = not re.search(r"(\d{2,4}|year|years|old|dec|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov)", cleaned_value.lower())
#         elif key in ["propertyPincode", "pincode", "code"]:
#             match = re.search(r"\b(\d{6})\b", cleaned_value)
#             if match: cleaned_value = match.group(1) 
#             else: invalid = True
#         elif key in ["adharCard", "panCard", "salarySlip", "SaleDeedCopy"]:
#             invalid = not re.search(r"[A-Za-z]", cleaned_value)
#         elif key == "meetingDate":
#             invalid = not re.search(r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|coming)", cleaned_value.lower())
#         elif key == "meetingTime":
#             invalid = not re.search(r"(\d|am|pm|noon|morning|afternoon|evening|night)", cleaned_value.lower())

#         if not invalid:
#             validated[key] = cleaned_value
#         else:
#             invalid_entries[key] = val

#     all_extracted_data[conversation_id].update(validated)
    
#     return all_extracted_data[conversation_id], invalid_entries, llm_duration

# # ----------------------------
# # Main Pipeline
# # ----------------------------
# def run_llm(conversation_id, text_data):
#     text_data = clean_glued_text(text_data)
#     memory, conversation_lock = get_memory_and_lock(conversation_id)

#     with conversation_lock:
#         # Perform Extraction
#         extracted_data, invalid_data, duration = extraction(conversation_id, text_data, memory)
        
#         # Save context
#         memory.save_context({"agent_input": text_data}, {"ai_output": "Extraction processed"})

#         # Prepare Result
#         final_extraction = extracted_data.copy()
#         final_extraction.update({key: "Invalid" for key in invalid_data.keys()})
        
#         final_result = {
#             "extraction": final_extraction,
#             "meta": {
#                 "llm_response_time_seconds": round(duration, 4)
#             }
#         }
        
#         print("\n--- RESULT ---")
#         print(json.dumps(final_result, indent=2))
#         return final_result

# # ----------------------------
# # Flask App
# # ----------------------------
# app = Flask(__name__)

# @app.route("/api/AIsuggestion", methods=["POST"])
# def llama_response():
#     try:
#         data = request.get_json()
#         call_id = data.get("call_id")
#         input_text = data.get("text", "")
#         logging.info(f"API Received: {call_id}, Input: {input_text}")

#         if not call_id:
#             return jsonify({"error": "Missing call_id"}), 400
        
#         if input_text is None:
#             input_text = ""

#         start_time = time.time()
#         result = run_llm(call_id, input_text)
#         end_time = time.time()

#         logging.info(f"Response Sent for {call_id} (Duration: {end_time-start_time:.2f}s)")
#         return jsonify({"response": result})
#     except Exception as e:
#         logging.exception(f"[API-ERROR] {e}")
#         return jsonify({"error": str(e)}), 500

# if __name__ == "__main__":
#     app.run(host="192.168.230.75", port=5007, debug=True, threaded=True)



'current code



# import threading
# import re
# import time
# import logging
# import sys
# import json
# import os
# from flask import Flask, request, jsonify


# 'packages  need to  download pip install flask langchain langchain-community langchain-google-genai langchain-core ,pip install google-generativeai flask'
# # --- Modern LangChain Imports ---
# from langchain_google_genai import ChatGoogleGenerativeAI
# try:
#     from langchain.memory import ConversationBufferWindowMemory
# except ImportError:
#     from langchain_community.memory import ConversationBufferWindowMemory

# from langchain_core.prompts import (
#     ChatPromptTemplate,
#     SystemMessagePromptTemplate,
#     HumanMessagePromptTemplate,
# )



# # ----------------------------
# # Logging Setup
# # ----------------------------
# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s [%(levelname)s] %(message)s",
#     handlers=[
#         logging.StreamHandler(sys.stdout),
#         logging.FileHandler("Gemini_Extraction.log", mode="a", encoding="utf-8")
#     ],
# )

# # ----------------------------
# # Global Variables
# # ----------------------------
# conversation_memories = {}
# conversation_locks = {}
# all_extracted_data = {}
# master_lock = threading.Lock()

# # ----------------------------
# # Configuration
# # ----------------------------
# if "GOOGLE_API_KEY" not in os.environ:
#     os.environ["GOOGLE_API_KEY"] = "AIzaSyA9p2nRaFKmqJ1JJLt9dS8L2A4r3qbgd6E"
#     # Abilash : AIzaSyCuykrEiP6eX8fnRpfXpuIC_sqDuKoHJa4
#     # rutuja :
#     #pritam : AIzaSyBqey6ekVtAC_QrMHqCtrbs_77yN6JSeIs
#     # surendar:AIzaSyA9p2nRaFKmqJ1JJLt9dS8L2A4r3qbgd6E,AIzaSyBQtMH9l8aTv0LSoYFndPZ42FFAVSLa8N0
#     # sanika : AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk
# # ----------------------------
# # Initialize Google Gemini LLM
# # ----------------------------
# logging.info("Initializing Google Gemini LLM...")

# # working models :
# # gemini-2.5-flash
# # gemini-2.5-flash-lite
# #gemini-pro
# # gemini-2.5-pro
# try:
#     llm = ChatGoogleGenerativeAI(
#         model="gemini-2.5-flash-lite",  # "gemini-2.5-flash","gemini-2.5-flash-lite","gemini-1.5-flash","gemini-1.5-pro"
#         temperature=0,              #Use gemini 2.5 flash lite (fastest + highest free tier limit)Use gemini 2.5 flash for slightly better accuracyUse gemini 2.5 pro only for validation, not real-time
#         max_output_tokens=8192,
#         # model_kwargs={"response_mime_type": "application/json"} 
#     )
#     logging.info("Google Gemini LLM initialized successfully.")
# except Exception as e:
#     logging.critical(f"Failed to initialize Gemini: {e}")
#     sys.exit(1)

# # ----------------------------
# # Prompt Templates (FIXED ESCAPING)
# # ----------------------------
# # NOTE: All JSON examples in the prompt below use {{ }} instead of { } 
# # to prevent LangChain from treating them as variables.

# extraction_rules = """### Role:
# You are an expert AI that extracts loan-related information from customer messages.

# ### Task:
# Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

# ### Special Rule: Exclude Internal Company Names
# - Never extract **“Bajaj Housing Finance”**, **“Bajaj Finance”**,**"Bajaj Centralized team"** or **“Bajaj Finserv”** , as the `bankName`. 
# These belong to your organization (the agent’s side), not the customer. 

# ### Critical Rules:
# 1. Extract ONLY if the customer explicitly states a value.
# 2. You will receive 'Collected data so far'. Use this to avoid confusion.
# 3. Use history for context.
# 4. Do NOT assume, infer, or guess any information.
# 5. Match extracted values to the closest keyword from the list below.
# 6. If the customer mentions multiple values, keep the LATEST one.
# 7. If the message contains NO loan-related information, return an empty JSON object: {{}}
# 8. If the customer mentions age, map it to dateOfBirth, and vice-versa Do NOT calculate the year..
# 9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.
# 10.follow 12 hour time format only when return output in time .
# 11.ALWAYS convert amounts written in words to numeric digits (e.g., convert "twenty thousand" to "20000", "5 Lakhs" to "500000"). Do NOT output words for amounts.
# 12.Do overwrite customer details with  co- applicant details such like (salary,company name ,date of birth)
# 13.dont match values paid emis to emi

# ### Keywords (Extract values for these ONLY): 
# **Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
# **Work Details**: companyName, designation, salary
# **Personal Details**: name, dateOfBirth
# **Property Details**: propertyMarketValue, propertyPincode, propertyLocation
# **Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
# **Meeting Details**: meetingDate, meetingTime

# ### Output Format:
# A single, flat JSON object. Do NOT output "NONE".
# If no data is found, output an empty JSON object: {{}}

# ### Examples:
# Input: "I'm working in sumasoft my earning 50k my role is Automation Engineer"
# Output:
# {{
#   "companyName": "sumasoft",
#   "designation": "Automation Engineer",
#   "salary": "50000"
# }}

# Input: "do you own any propety ? yes an Apartment, it's in Pune pincode is 643203 and value may be 2cr"
# Output:
# {{  
#   "propertyLocation": "Pune",
#   "propertyMarketValue": "20000000",
#   "propertyPincode": "643203"
# }}

# Input: "How are you doing today?"
# Output:
# {{}}

# ### Important:
# - Output ONLY the JSON object.
# - Do NOT add explanations, notes, or extra text.
# """

# human_message_extraction = '''
# --- [Previous Conversation History] ---
# {history}
# --- [End of History] ---

# Collected data so far: {collected_data}
# Customer's LATEST message: {text_data}
# '''

# extraction_prompt = ChatPromptTemplate.from_messages([
#     SystemMessagePromptTemplate.from_template(extraction_rules),
#     HumanMessagePromptTemplate.from_template(human_message_extraction)
# ])

# # ----------------------------
# # Helper Functions
# # ----------------------------
# def clean_glued_text(text):
#     if not text: return text
#     text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
#     text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
#     return text

# def clean_key(key):
#     return re.sub(r"[^A-Za-z0-9]", "", key.strip())

# def parse_amount(amount_str):
#     if not isinstance(amount_str, str) or not amount_str.strip(): return None
#     s = amount_str.lower().replace(",", "").strip()
#     try:
#         number_match = re.search(r"(\d+(\.\d+)?)", s)
#         if not number_match: return None
#         value = float(number_match.group(1))
#         if 'cr' in s or 'crore' in s: return value * 10_000_000 
#         elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
#         elif 'k' in s or 'thousand' in s: return value * 1_000 
#         return value
#     except Exception: return None

# # ----------------------------
# # Memory Management
# # ----------------------------

# def get_memory_and_lock(conversation_id):
#     with master_lock:
#         if conversation_id not in conversation_memories:
#             conversation_memories[conversation_id] = ConversationBufferWindowMemory(k=2)
#             conversation_locks[conversation_id] = threading.Lock()
#     return conversation_memories[conversation_id], conversation_locks[conversation_id]


# # ----------------------------
# # Extraction Logic
# # ----------------------------
# def extraction(conversation_id, text_data, memory):
#     if conversation_id not in all_extracted_data:
#         all_extracted_data[conversation_id] = {}
#     current_data = all_extracted_data.get(conversation_id, {})

#     past_conversation = memory.load_memory_variables({}).get("history", "")
#     chain = extraction_prompt | llm
    
#     llm_duration = 0
#     try:
#         logging.info(f"[EXTRACTION] Running for conversation {conversation_id}")
        
#         # --- TIMER START ---
#         start_t = time.time()
        
#         result = chain.invoke({
#             "history": past_conversation,
#             "collected_data": json.dumps(current_data), 
#             "text_data": text_data
#         })
        
#         # --- TIMER END ---
#         end_t = time.time()
#         llm_duration = end_t - start_t
#         logging.info(f"[EXTRACTION] Gemini Latency: {llm_duration:.4f}s")

#         raw_output = str(result.content).strip()
#     except Exception as e:
#         logging.exception(f"[EXTRACTION-ERROR] {e}")
#         return {}, {}, llm_duration

#     # Cleanup Markdown
#     raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
#     raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)

#     if not raw_output.startswith("{") or not raw_output.endswith("}"):
#         json_match = re.search(r"\{[\s\S]*\}", raw_output)
#         raw_output = json_match.group(0) if json_match else "{}"

#     raw_extracted = {}
#     try:
#         parsed_json = json.loads(raw_output)
#         if parsed_json:
#             raw_extracted = {
#                 clean_key(k): str(v).strip() 
#                 for k, v in parsed_json.items() 
#                 if str(v).strip().lower() not in ["none", "", "n/a"]
#             }
#     except json.JSONDecodeError:
#         pass

#     # Post-processing Pincode
#     if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
#         location_val = raw_extracted["propertyLocation"]
#         pincode_match = re.search(r"\b(\d{6})\b", location_val)
#         if pincode_match:
#             pincode = pincode_match.group(1)
#             raw_extracted["propertyPincode"] = pincode
#             raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")

#     # Document Inference
#     doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
#     if "documents" in raw_extracted or "all documents" in text_data.lower():
#         for k in doc_keys:
#             if k not in raw_extracted and k not in current_data:
#                 raw_extracted[k] = "Yes (Inferred)"

#     # Validation
#     validated = {}
#     invalid_entries = {}
    
#     raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
#     raw_outstanding = raw_extracted.get("outstandingAmount", "")
#     raw_emi = raw_extracted.get("EMI", "") 

#     sanction_amount = parse_amount(raw_sanction)
#     outstanding_amount = parse_amount(raw_outstanding)
#     emi_amount = parse_amount(raw_emi) 

#     for key, val in raw_extracted.items():
#         cleaned_value = val.strip().strip('"')
#         invalid = False

#         # Regex Validation
#         if key in ["companyName", "designation", "name", "bankName", "loanType", "propertyType", "propertyLocation", "propertyStatus", "employmentType", "otherObligations", "prepaymentHistory", "BankStatement6Months"]:
#             invalid = not re.search(r"[A-Za-z0-9]", cleaned_value)

#         elif key in ["sanctionAmount", "EMI", "tenure", "loanStartDate", "salary", "propertyMarketValue", "outstandingAmount"]:
#             invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
#             # Logic Checks
#             if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
#                  if outstanding_amount > sanction_amount: invalid = True
#             if key == "EMI" and not invalid and sanction_amount and emi_amount:
#                  if emi_amount > sanction_amount: invalid = True
#         elif key == "rateOfInterest":
#             match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
#             if match and 0 < float(match.group(1)) <= 50: cleaned_value = match.group(1) 
#             else: invalid = True
#         elif key == "CIBILScore":
#             match = re.search(r"\b(\d{3,4})\b", cleaned_value)
#             if match and 300 <= int(match.group(1)) <= 900: cleaned_value = match.group(1)
#             else: invalid = True
#         elif key in ["dateOfBirth", "age"]:
#             invalid = not re.search(r"(\d{2,4}|year|years|old|dec|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov)", cleaned_value.lower())
#         elif key in ["propertyPincode", "pincode", "code"]:
#             match = re.search(r"\b(\d{6})\b", cleaned_value)
#             if match: cleaned_value = match.group(1) 
#             else: invalid = True
#         elif key in ["adharCard", "panCard", "salarySlip", "SaleDeedCopy"]:
#             invalid = not re.search(r"[A-Za-z]", cleaned_value)
#         elif key == "meetingDate":
#             invalid = not re.search(r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|coming)", cleaned_value.lower())
#         elif key == "meetingTime":
#             invalid = not re.search(r"(\d|am|pm|noon|morning|afternoon|evening|night)", cleaned_value.lower())

#         if not invalid:
#             validated[key] = cleaned_value
#         else:
#             invalid_entries[key] = val

#     all_extracted_data[conversation_id].update(validated)
    
#     return all_extracted_data[conversation_id], invalid_entries, llm_duration

# # ----------------------------
# # Main Pipeline
# # ----------------------------
# def run_llm(conversation_id, text_data):
#     text_data = clean_glued_text(text_data)
#     memory, conversation_lock = get_memory_and_lock(conversation_id)

#     with conversation_lock:
#         # Perform Extraction
#         extracted_data, invalid_data, duration = extraction(conversation_id, text_data, memory)
        
#         # Save context
#         memory.save_context({"agent_input": text_data}, {"ai_output": "Extraction processed"})

#         # Prepare Result
#         final_extraction = extracted_data.copy()
#         final_extraction.update({key: "Invalid" for key in invalid_data.keys()})
        
#         final_result = {
#             "extraction": final_extraction,
#             "meta": {
#                 "llm_response_time_seconds": round(duration, 4)
#             }
#         }
        
#         result_json_string = json.dumps(final_result, indent=2)
        
#         # Log to file
#         logging.info(f"Generated Output for {conversation_id}:\n{result_json_string}")
        
      
#         print("\n--- RESULT ---")
#         print(result_json_string)      
#         return final_result

# # ----------------------------
# # Execution Entry Point
# # ----------------------------

# if __name__ == "__main__":
#     print("=== AI Loan Extraction (CLI) ===")
#     conversation_id = None 
#     while True:
#         try:
#             text_data = input("\nCustomer message: ")
#         except EOFError:
#             break
        
#         if not text_data.strip():
#             print("Empty input.")
#             continue

#         # --- NEW CODE START ---
#         # Explicitly log the user input so it appears in the file
#         logging.info(f"CLI User Input: {text_data}") 
#         # --- NEW CODE END ---

#         if conversation_id is None:
#             conversation_id = input("Enter Call ID: ").strip() or "cli_test"
#             print(f"Using Call ID: {conversation_id}")
            
#         # Run Pipeline
#         run_llm(conversation_id, text_data)
        
#         # Small sleep to respect free tier rate limits (15 RPM)
#         time.sleep(1)

# # app = Flask(__name__)

# # @app.route("/api/AIsuggestion", methods=["POST"])
# # def llama_response():
# #     try:
# #         data = request.get_json()
# #         call_id = data.get("call_id")
# #         input_text = data.get("text", "")
# #         logging.info(f"API Recevied:{call_id},{input_text}")

# #         if not call_id:
# #             return jsonify({"error": "Missing call_id"}), 400
        
# #         if input_text is None:
# #             input_text = ""

# #         start_time = time.time()
# #         result = run_llm(call_id, input_text)
# #         end_time = time.time()

# #         logging.info(f"Ai Response for call_id={call_id}, duration={end_time-start_time:.2f}s")
# #         return jsonify({"response": result})
# #     except Exception as e:
# #         logging.exception(f"[API-ERROR] {e}")
# #         return jsonify({"error": str(e)}), 500

# # if __name__ == "__main__":
# #     app.run(host="192.168.230.75", port=5007, debug=True, threaded=True)



# # working models :
# # gemini-2.5-flash
# # gemini-2.5-flash-lite
# #gemini-pro
# # gemini-2.5-pro

# # Abilash : AIzaSyCuykrEiP6eX8fnRpfXpuIC_sqDuKoHJa4
# # rutuja :
# #pritam : AIzaSyBqey6ekVtAC_QrMHqCtrbs_77yN6JSeIs
# # surendar:AIzaSyA9p2nRaFKmqJ1JJLt9dS8L2A4r3qbgd6E,AIzaSyBQtMH9l8aTv0LSoYFndPZ42FFAVSLa8N0,AIzaSyAcpoDxqR9joMZrIoZVvHpTbsxBeCkKgEc
# # sanika : AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk


# # llm = ChatGoogleGenerativeAI(
# #     model="gemini-2.5-flash-lite",  # "gemini-2.5-flash","gemini-2.5-flash-lite","gemini-1.5-flash","gemini-1.5-pro"
# #     temperature=0,              #Use gemini 2.5 flash lite (fastest + highest free tier limit)Use gemini 2.5 flash for slightly better accuracyUse gemini 2.5 pro only for validation, not real-time
# #     max_output_tokens=8192,
# #     # model_kwargs={"response_mime_type": "application/json"} 
# # )



import threading
import re
import time
import logging
import sys
import json
import os
from flask import Flask, request, jsonify
from dotenv import load_dotenv 
from datetime import datetime, timedelta
# --- Modern LangChain Imports ---
from langchain_google_genai import ChatGoogleGenerativeAI
try:
    from langchain.memory import ConversationBufferWindowMemory
except ImportError:
    from langchain_community.memory import ConversationBufferWindowMemory

from langchain_core.prompts import (
    ChatPromptTemplate,
    SystemMessagePromptTemplate,
    HumanMessagePromptTemplate,
)

# ----------------------------
# Logging Setup
# ----------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("Gemini_Extraction1.log", mode="a", encoding="utf-8")
    ],
)

# ----------------------------
# Global Variables
# ----------------------------
conversation_memories = {}
conversation_locks = {}
all_extracted_data = {}
master_lock = threading.Lock()

# ----------------------------
# Configuration (UPDATED)
# ----------------------------
# 1. Load variables from the .env file
load_dotenv()

# 2. Check if the key exists in the environment
if not os.environ.get("GOOGLE_API_KEY"):
    logging.critical("ERROR: GOOGLE_API_KEY not found. Please create a .env file or set the environment variable.")
    sys.exit(1)

# ----------------------------
# Initialize Google Gemini LLM
# ----------------------------
logging.info("Initializing Google Gemini LLM...")

try:
    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash-lite", 
        temperature=0,             
        max_output_tokens=8192,
    )
    logging.info("Google Gemini LLM initialized successfully.")
except Exception as e:
    logging.critical(f"Failed to initialize Gemini: {e}")
    sys.exit(1)


extraction_rules = """### Role:
You are an expert AI that extracts loan-related information from customer messages.

### Task:
Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

### Special Rule: Exclude Internal Company Names
- Never extract **“Bajaj Housing Finance”**, **“Bajaj Finance”**,**"Bajaj Centralized team"** or **“Bajaj Finserv”** , as the `bankName`. 
These belong to your organization (the agent’s side), not the customer. 

### Critical Rules:
1. Extract ONLY if the customer explicitly states a value.
2. You will receive 'Collected data so far'. Use this to avoid confusion.
3. Use history for context.
4. Do NOT assume, infer, or guess any information.
5. Match extracted values to the closest keyword from the list below.
6. If the customer mentions multiple values, keep the LATEST one.
7. If the message contains NO loan-related information, return an empty JSON object: {{}}
8. If the customer mentions age, map it to dateOfBirth, and vice-versa Do NOT calculate the year..
9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.
10.follow 12 hour time format only when return output in time Do **NOT** try to fix or separate malformed numbers ONLY extract time if it clearly contains a separator (e.g., "1:30", "5.30") or is a whole hour (e.g.,"5 pm").**IGNORE** raw number sequences like "1234", "1800", "12345"
11. Do NOT convert amounts. If the user says "5 cr", "50 lakhs", or "20k", extract exactly "5 cr", "50 lakhs", or "20k". Let the system handle the conversion.
12.**CO-APPLICANT EXCLUSION:** If the input mentions a third party (**Husband, Wife, Spouse, Brother, Sister, Father, Mother, Friend, Partner, Co-applicant he,she,him,his,her **), you must **IGNORE** any details associated with them. 
    - Do NOT extract their salary, company, designation, or DOB,relationship.
    - Return an empty JSON {{}} if the data belongs to them.
13. Do NOT extract the count of EMIs paid (e.g., "15 EMIs") as the 'EMI' amount. 'EMI' must be the monthly installment money.
14. **Unrealistic & Nuance Filter:** Do NOT extract unrealistic or nuance values. If a value is vague (e.g., "good salary", "few years"), impossible (e.g., "Age: 200", "Salary: 10 rupees"), or conversational filler, you MUST ignore it and return {{}}.
15. **Boolean Handling:** For 'otherObligations', if the user answers "Yes","i have", (indicating they have loans like carloan,personal loan,Business loan), extract "True". If they answer "No","i dont have" extract "False".

### Keywords (Extract values for these ONLY): 
**Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
**Work Details**: companyName, designation, salary
**Personal Details**: name, dateOfBirth
**Property Details**: propertyMarketValue, propertyPincode, propertyLocation,propertyType
**Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
**Meeting Details**: meetingDate, meetingTime

### Output Format:
A single, flat JSON object. Do NOT output "NONE".
If no data is found, output an empty JSON object: {{}}

### Examples:
Input: "I'm working in sumasoft my earning 50k my role is Automation Engineer"
Output:
{{
  "companyName": "sumasoft",
  "designation": "Automation Engineer",
  "salary": "50000"
}}

Input: "do you own any propety ? yes an Apartment, it's in Pune pincode is 643203 and value may be 2cr"
Output:
{{  
  "propertyLocation": "Pune",
  "propertyMarketValue": "20000000",
  "propertyPincode": "643203"
}}

Input: "How are you doing today?"
Output:
{{}}

### Important:
- Output ONLY the JSON object.
- Do NOT add explanations, notes, or extra text.
"""

human_message_extraction = '''
--- [Previous Conversation History] ---
{history}
--- [End of History] ---

Collected data so far: {collected_data}
Customer's LATEST message: {text_data}
'''

extraction_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(extraction_rules),
    HumanMessagePromptTemplate.from_template(human_message_extraction)
])

# ----------------------------
# Helper Functions
# ----------------------------
def clean_glued_text(text):
    if not text: return text
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
    return text

def clean_key(key):
    return re.sub(r"[^A-Za-z0-9]", "", key.strip())

def parse_amount(amount_str):
    if not isinstance(amount_str, str) or not amount_str.strip(): return None
    s = amount_str.lower().replace(",", "").strip()
    try:
        number_match = re.search(r"(\d+(\.\d+)?)", s)
        if not number_match: return None
        value = float(number_match.group(1))
        
        # Order matters: Check 'crore'/'cr' before 'k'
        if 'cr' in s or 'crore' in s: return value * 10_000_000 
        elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
        elif 'k' in s or 'thousand' in s: return value * 1_000 
        return value
    except Exception: return None

# ----------------------------
# Memory Management
# ----------------------------

def get_memory_and_lock(conversation_id):
    with master_lock:
        if conversation_id not in conversation_memories:
            conversation_memories[conversation_id] = ConversationBufferWindowMemory(k=2)
            conversation_locks[conversation_id] = threading.Lock()
    return conversation_memories[conversation_id], conversation_locks[conversation_id]


def parse_relative_date(text):
    # logic to convert "next friday", "tomorrow" to actual datetime objects
    # If you don't have this function yet, remove the logic inside "elif key == 'meetingDate':"
    return None

# ----------------------------
# Extraction Logic
# ----------------------------
def extraction(conversation_id, text_data, memory):
    if conversation_id not in all_extracted_data:
        all_extracted_data[conversation_id] = {}
    current_data = all_extracted_data.get(conversation_id, {})

    past_conversation = memory.load_memory_variables({}).get("history", "")
    chain = extraction_prompt | llm
    
    llm_duration = 0
    try:
        logging.info(f"[EXTRACTION] Running for conversation {conversation_id}")
        start_t = time.time()
        result = chain.invoke({
            "history": past_conversation,
            "collected_data": json.dumps(current_data), 
            "text_data": text_data
        })
        end_t = time.time()
        llm_duration = end_t - start_t
        logging.info(f"[EXTRACTION] Gemini Latency: {llm_duration:.4f}s")
        raw_output = str(result.content).strip()
    except Exception as e:
        logging.exception(f"[EXTRACTION-ERROR] {e}")
        return {}, {}, llm_duration

    # Cleanup Markdown
    raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
    raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)
    if not raw_output.startswith("{") or not raw_output.endswith("}"):
        json_match = re.search(r"\{[\s\S]*\}", raw_output)
        raw_output = json_match.group(0) if json_match else "{}"

    raw_extracted = {}
    try:
        parsed_json = json.loads(raw_output)
        if parsed_json:
            raw_extracted = {
                clean_key(k): str(v).strip() 
                for k, v in parsed_json.items() 
                if str(v).strip().lower() not in ["none", "", "n/a"]
            }
    except json.JSONDecodeError:
        pass

    # Post-processing Pincode
    if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
        location_val = raw_extracted["propertyLocation"]
        pincode_match = re.search(r"\b(\d{6})\b", location_val)
        if pincode_match:
            pincode = pincode_match.group(1)
            raw_extracted["propertyPincode"] = pincode
            raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")

    # Document Inference
    doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
    if "documents" in raw_extracted or "all documents" in text_data.lower():
        for k in doc_keys:
            if k not in raw_extracted and k not in current_data:
                raw_extracted[k] = "Yes (Inferred)"

    # Validation Setup
    validated = {}
    invalid_entries = {}
    
    raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
    raw_outstanding = raw_extracted.get("outstandingAmount", "")
    raw_emi = raw_extracted.get("EMI", "") 

    sanction_amount = parse_amount(raw_sanction)
    outstanding_amount = parse_amount(raw_outstanding)
    emi_amount = parse_amount(raw_emi) 

    for key, val in raw_extracted.items():
        cleaned_value = val.strip().strip('"')
        invalid = False

        # Group 1: STRICT TEXT ONLY
        if key in ["name", "bankName", "loanType", "propertyType", "propertyStatus", "employmentType"]:
            if not re.search(r"[A-Za-z]", cleaned_value): invalid = True
            elif re.search(r"\d", cleaned_value): invalid = True
            elif len(cleaned_value) < 3 or len(set(cleaned_value.lower())) == 1: invalid = True
            elif cleaned_value.lower() in ["xyz", "abc", "test", "dummy", "sample", "none", "null","asdf", "qwer", "qaz", "wsx", "zxcv", "hjk", "tyu", "bnm","abcd", "1234", "0000", "1111", "xx", "xxx", "xxxx", "aaaa", "bbbb""none", "null", "nil", "n/a", "na", "void", "undefined", "nan", "empty","blank", "zero", "not applicable", "unknown",]: invalid = True

        # Group 2: ALPHANUMERIC ALLOWED
        elif key in ["companyName", "designation", "propertyLocation", "otherObligations", "prepaymentHistory"]:
            if not re.search(r"[A-Za-z]", cleaned_value): invalid = True
            elif len(cleaned_value) < 2: invalid = True
            elif cleaned_value.lower() in [ "xyz", "abc", "test", "na", "nil", "1234ed", "pqrs", "dummy", "sample", "none", "null", "asdf", "qwer", "qaz", "wsx", "zxcv","hjk", "tyu", "bnm", "abcd","1234", "0000", "1111","xx", "xxx", "xxxx","aaaa", "bbbb","n/a", "void", "undefined","nan", "empty", "blank","zero", "not applicable", "unknown"]: invalid = True

        # --- SPECIAL VALIDATION: TENURE ---
        elif key == "tenure":
             match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
             if not match:
                 invalid = True
             else:
                 val_num = float(match.group(1))
                 is_months = "month" in cleaned_value.lower()
                 if is_months:
                     if val_num > 360: invalid = True
                 else:
                     if val_num > 30: invalid = True


        # --- NEW: SALARY VALIDATION ( > 5000 AND < 10,00,000 ) ---
        elif key in ["salary", "coApplicantSalary"]:
             amt = parse_amount(cleaned_value)
             if amt is None:
                 invalid = True
             else:
                 # STRICT RULE: Must be > 5000. 
                 # Added Upper Limit 10,00,000 to prevent Loan Amount confusion.
                 if amt <= 5000 or amt > 1000000:
                     invalid = True

       
        # Group 3: NUMERIC & AMOUNT FIELDS
        elif key in ["sanctionAmount", "EMI", "loanStartDate", "propertyMarketValue", "outstandingAmount", "salary", "coApplicantSalary"]:
            
            # 1. Basic Regex Check
            invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
            
            # 2. CALCULATE NUMERIC VALUE (The Fix)
            # We try to convert "5 cr" -> 50000000.0 here
            parsed_val = parse_amount(cleaned_value)

            if parsed_val is not None:
                # 3. Special Logic: Check if "EMI" looks like a count (e.g., "18")
                if key == "EMI" and parsed_val < 500:
                    continue # Skip this entry, it's likely a count of months, not money

                # 4. Special Logic: Reject tiny amounts for big fields
                if key in ["sanctionAmount", "outstandingAmount", "propertyMarketValue"] and parsed_val < 1000:
                    invalid = True
                
                # 5. OVERWRITE the text value with the calculated number
                # This ensures "5 cr" becomes "50000000" in the final JSON
                if not invalid and key != "loanStartDate":
                    cleaned_value = str(int(parsed_val))
            
            # Logic Checks against other fields
            if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
                 if outstanding_amount > sanction_amount: invalid = True
            if key == "EMI" and not invalid and sanction_amount and emi_amount:
                 if emi_amount > sanction_amount: invalid = True
            # Logic Checks against other fields
            if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
                 if outstanding_amount > sanction_amount: invalid = True
            if key == "EMI" and not invalid and sanction_amount and emi_amount:
                 if emi_amount > sanction_amount: invalid = True
        
        # Group 4: SPECIFIC FORMATS
        elif key == "rateOfInterest":
            match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
            if match and 0 < float(match.group(1)) <= 50: cleaned_value = match.group(1) 
            else: invalid = True
        
        elif key == "CIBILScore":
            match = re.search(r"\b(\d{3,4})\b", cleaned_value)
            if match and 300 <= int(match.group(1)) <= 900: cleaned_value = match.group(1)
            else: invalid = True
        
        # STRICT DATE OF BIRTH / AGE VALIDATION
        elif key in ["dateOfBirth", "age"]:
             year_match = re.fullmatch(r"(19|20)\d{2}", cleaned_value)
             age_match = re.fullmatch(r"\d{2}", cleaned_value)
             date_match = re.search(r"\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}", cleaned_value)
             month_match = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", cleaned_value.lower())

             if year_match:
                 if not (1950 <= int(cleaned_value) <= 2007): invalid = True 
             elif age_match:
                 if not (18 <= int(cleaned_value) <= 75): invalid = True
             elif not (date_match or month_match):
                 invalid = True
        
        elif key in ["propertyPincode", "pincode", "code"]:
            match = re.search(r"\b(\d{6})\b", cleaned_value)
            if match: cleaned_value = match.group(1) 
            else: invalid = True
        
        elif key in ["adharCard", "panCard", "salarySlip", "SaleDeedCopy", "bankStatement6Months"]:
            invalid = not re.search(r"[A-Za-z]", cleaned_value)
        
        # ---------------------------------------------------------
        # UPDATED MEETING DATE VALIDATION (Handles Abbreviations & Past Dates)
        # ---------------------------------------------------------

        # ---------------------------------------------------------
        # UPDATED MEETING DATE VALIDATION (Numeric & Text Months)
        # ---------------------------------------------------------
        # ---------------------------------------------------------
        # UPDATED MEETING DATE VALIDATION (Numeric & Text Months)
        # ---------------------------------------------------------
        elif key == "meetingDate":
            cleaned_lower = cleaned_value.lower()
            
            # Pattern 1: Numeric (e.g., 30/12/2025, 30-12-2025)
            # FIX: Changed (20)\d\d to ((?:19|20)\d\d) to capture full year
            num_match = re.search(r"\b(0?[1-9]|[12][0-9]|3[01])[-/\.](0?[1-9]|1[0-2])[-/\.]((?:19|20)\d\d)\b", cleaned_value)
            
            # Pattern 2: Alphanumeric (e.g., 30 dec 2025, 1st jan 2026)
            # FIX: Changed (20)\d\d to ((?:19|20)\d\d) to capture full year
            alpha_match = re.search(r"\b(0?[1-9]|[12][0-9]|3[01])(?:st|nd|rd|th)?[\s\-\/\.]+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-\/\.]*((?:19|20)\d\d)\b", cleaned_lower)

            # Pattern 3: Relative Keywords (e.g., tomorrow, next monday)
            keyword_match = re.search(r"\b(today|tomorrow|day after|next|coming|monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)\b", cleaned_lower)

            if num_match:
                try:
                    # Parse Numeric Date
                    d, m, y = int(num_match.group(1)), int(num_match.group(2)), int(num_match.group(3))
                    extracted_date = datetime(y, m, d)
                    # Check if past
                    if extracted_date < datetime.now().replace(hour=0, minute=0, second=0, microsecond=0):
                        invalid = True 
                except ValueError: invalid = True

            elif alpha_match:
                try:
                    # Parse Text Date (Map 'dec' to 12)
                    month_map = {"jan":1, "feb":2, "mar":3, "apr":4, "may":5, "jun":6, "jul":7, "aug":8, "sep":9, "oct":10, "nov":11, "dec":12}
                    d = int(alpha_match.group(1))
                    m_str = alpha_match.group(2)[:3] # Get first 3 chars (e.g. 'dec')
                    y = int(alpha_match.group(3)) # Now this captures '2025', not '20'
                    
                    extracted_date = datetime(y, month_map[m_str], d)
                    # Check if past
                    if extracted_date < datetime.now().replace(hour=0, minute=0, second=0, microsecond=0):
                        invalid = True
                except ValueError: invalid = True

            elif keyword_match:
                pass # Relative dates are accepted as is

            else:
                invalid = True # No format matched


        # ---------------------------------------------------------
        # UPDATED STRICT MEETING TIME VALIDATION
        # ---------------------------------------------------------
        elif key == "meetingTime":
            cleaned_value_lower = cleaned_value.lower()            
            
            
            valid_12h_pattern = re.search(r"\b(0?[1-9]|1[0-2])([:\.][0-5][0-9])?\s*(am|pm)\b", cleaned_value_lower)
            
            # Additional Check: Reject raw 4-digit numbers strictly (just in case prompt leaks them without am/pm)
            if re.fullmatch(r"\d{4}", cleaned_value_lower):
                valid_12h_pattern = False

            if valid_12h_pattern:
                pass # Valid 12-hour format (e.g., "12:34 pm", "2 pm", "2.30 am")
            else:
                invalid = True # Rejects "1234 am", "14:00", "13:00"
        
        if not invalid:
            validated[key] = cleaned_value
        else:
            validated[key] = "Invalid" 
            invalid_entries[key] = val

    all_extracted_data[conversation_id].update(validated)
    return all_extracted_data[conversation_id], invalid_entries, llm_duration
    
# ----------------------------
# Main Pipeline
# ----------------------------
def run_llm(conversation_id, text_data):
    text_data = clean_glued_text(text_data)
    memory, conversation_lock = get_memory_and_lock(conversation_id)

    with conversation_lock:
        # Perform Extraction
        extracted_data, invalid_data, duration = extraction(conversation_id, text_data, memory)
        
        # Save context
        memory.save_context({"agent_input": text_data}, {"ai_output": "Extraction processed"})

        # Prepare Result
        final_extraction = extracted_data.copy()
        final_extraction.update({key: "Invalid" for key in invalid_data.keys()})
        
        final_result = {
            "extraction": final_extraction,
            "meta": {
                "llm_response_time_seconds": round(duration, 4)
            }
        }
        
        result_json_string = json.dumps(final_result, indent=2)
        
        # Log to file
        logging.info(f"Generated Output for {conversation_id}:\n{result_json_string}")
        
      
        print("\n--- RESULT ---")
        print(result_json_string)      
        return final_result

# ----------------------------
# Execution Entry Point
# ----------------------------

if __name__ == "__main__":
    print("=== AI Loan Extraction (CLI) ===")
    conversation_id = None 
    while True:
        try:
            text_data = input("\nCustomer message: ")
        except EOFError:
            break
        
        if not text_data.strip():
            print("Empty input.")
            continue

        # --- NEW CODE START ---
        # Explicitly log the user input so it appears in the file
        logging.info(f"CLI User Input: {text_data}") 
        # --- NEW CODE END ---

        if conversation_id is None:
            conversation_id = input("Enter Call ID: ").strip() or "cli_test"
            print(f"Using Call ID: {conversation_id}")
            
        # Run Pipeline
        run_llm(conversation_id, text_data)
        
        # Small sleep to respect free tier rate limits (15 RPM)
        time.sleep(1)

# app = Flask(__name__)

# @app.route("/api/AIsuggestion", methods=["POST"])
# def llama_response():
#     try:
#         data = request.get_json()
#         call_id = data.get("call_id")
#         input_text = data.get("text", "")
#         logging.info(f"API Recevied:{call_id},{input_text}")

#         if not call_id:
#             return jsonify({"error": "Missing call_id"}), 400
        
#         if input_text is None:
#             input_text = ""

#         start_time = time.time()
#         result = run_llm(call_id, input_text)
#         end_time = time.time()

#         logging.info(f"Ai Response for call_id={call_id}, duration={end_time-start_time:.2f}s")
#         return jsonify({"response": result})
#     except Exception as e:
#         logging.exception(f"[API-ERROR] {e}")
#         return jsonify({"error": str(e)}), 500

# if __name__ == "__main__":
#     app.run(host="192.168.230.75", port=5007, debug=True, threaded=True)



# working models :
# gemini-2.5-flash
# gemini-2.5-flash-lite
#gemini-pro
# gemini-2.5-pro

# Abilash : AIzaSyCuykrEiP6eX8fnRpfXpuIC_sqDuKoHJa4
# rutuja :
#pritam : AIzaSyBqey6ekVtAC_QrMHqCtrbs_77yN6JSeIs
# surendar:AIzaSyA9p2nRaFKmqJ1JJLt9dS8L2A4r3qbgd6E,AIzaSyBQtMH9l8aTv0LSoYFndPZ42FFAVSLa8N0,AIzaSyAcpoDxqR9joMZrIoZVvHpTbsxBeCkKgEc
# sanika : AIzaSyCSQVwklrJ11uMi1rVyjqWmNCcerEqLiWk


# llm = ChatGoogleGenerativeAI(
#     model="gemini-2.5-flash-lite",  # "gemini-2.5-flash","gemini-2.5-flash-lite","gemini-1.5-flash","gemini-1.5-pro"
#     temperature=0,              #Use gemini 2.5 flash lite (fastest + highest free tier limit)Use gemini 2.5 flash for slightly better accuracyUse gemini 2.5 pro only for validation, not real-time
#     max_output_tokens=8192,
#     # model_kwargs={"response_mime_type": "application/json"} 
# )
'