# # import re
# # import copy
# # import json
# # import logging
# # from datetime import datetime, timedelta
# # from dateutil import parser
# # from llama_calling import get_followup_question
# # import threading, time
# # from word2number import w2n

# # # --- SETUP AND CONSTANTS ---
# # logging.getLogger("span_marker").setLevel(logging.ERROR)

# # def keep_llama_alive():
# #     while True:
# #         try:
# #             get_followup_question("ping")
# #         except Exception as e:
# #             print("⚠️ LLaMA keep-alive failed:", e)
# #         time.sleep(300)

# # threading.Thread(target=keep_llama_alive, daemon=True).start()

# # # ---------------------
# # # GEMINI EXTRACTION LOGIC (Integrated from gemini_extraction.py)
# # # ---------------------

# # # Helper Functions
# # def clean_glued_text(text):
# #     if not text: return text
# #     text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
# #     text = re.sub(r"(\?)([a-zA-Z])", r"\1 \2", text)
# #     return text

# # def clean_key(key):
# #     return re.sub(r"[^A-Za-z0-9]", "", key.strip())

# # def parse_amount(amount_str):
# #     if not isinstance(amount_str, str) or not amount_str.strip(): return None
# #     s = amount_str.lower().replace(",", "").strip()
# #     try:
# #         number_match = re.search(r"(\d+(\.\d+)?)", s)
# #         if not number_match: return None
# #         value = float(number_match.group(1))
# #         if 'cr' in s or 'crore' in s: return value * 10_000_000 
# #         elif 'lakh' in s or 'lac' in s or 'lk' in s: return value * 100_000 
# #         elif 'k' in s or 'thousand' in s: return value * 1_000 
# #         return value
# #     except Exception: return None

# # # Field name mapping from Gemini (camelCase) to our system
# # GEMINI_TO_SYSTEM_FIELD_MAP = {
# #     "name": "Customer Name",
# #     "bankName": "Bank",
# #     "loanType": "Loan Type",
# #     "rateOfInterest": "ROI",
# #     "sanctionAmount": "Sanctioned Amount",
# #     "EMI": "EMI",
# #     "CIBILScore": "CIBIL Score",
# #     "tenure": "Tenure",
# #     "outstandingAmount": "Outstanding",
# #     "otherObligations": "Other Loan Status",
# #     "companyName": "Company",
# #     "designation": "Customer Designation",
# #     "salary": "Salary",
# #     "dateOfBirth": "DOB",
# #     "propertyMarketValue": "Property Value",
# #     "propertyPincode": "Pincode",
# #     "propertyLocation": "Property Location",
# #     "propertyType": "Property Type",
# #     "adharCard": "Aadhar Card",
# #     "panCard": "PAN Card",
# #     "salarySlip": "Salary Slip",
# #     "bankStatement6Months": "Bank Statement",
# #     "saleDeedCopy": "Sale Deed",
# #     "meetingDate": "Meeting Date",
# #     "meetingTime": "Meeting Time"
# # }

# # def llm_extract_fields(customer_input: str, missing_fields: list, conversation_summary: dict):
# #     """
# #     Use Gemini LLM to extract structured data from natural language input.
# #     Integrates complete extraction logic from gemini_extraction.py
# #     Returns a dictionary of field: value pairs.
# #     """
# #     if not missing_fields or len(customer_input.split()) < 2:
# #         return {}
    
# #     # Clean input text
# #     customer_input = clean_glued_text(customer_input)
    
# #     # Build context of what we already know (convert to Gemini field names)
# #     known_data_system = {k: v.get('parsed') for k, v in conversation_summary.items() if v.get('parsed')}
# #     # Convert system field names to Gemini camelCase for context
# #     known_data_gemini = {}
# #     reverse_map = {v: k for k, v in GEMINI_TO_SYSTEM_FIELD_MAP.items()}
# #     for sys_field, value in known_data_system.items():
# #         gemini_field = reverse_map.get(sys_field, sys_field)
# #         known_data_gemini[gemini_field] = value
# #     known_str = json.dumps(known_data_gemini, indent=2) if known_data_gemini else "None"
    
# #     # Use Gemini's prompt template (adapted from gemini_extraction.py)
# #     extraction_rules = """### Role:
# # You are an expert AI that extracts loan-related information from customer messages.

# # ### Task:
# # Extract values ONLY from the LATEST CUSTOMER message and return a single JSON object.

# # ### Special Rule: Exclude Internal Company Names
# # - Never extract **"Bajaj Housing Finance"**, **"Bajaj Finance"**,**"Bajaj Centralized team"** or **"Bajaj Finserv"** , as the `bankName`. 
# # These belong to your organization (the agent's side), not the customer. 

# # ### Critical Rules:
# # 1. Extract ONLY if the customer explicitly states a value.
# # 2. You will receive 'Collected data so far'. Use this to avoid confusion.
# # 3. Use history for context.
# # 4. Do NOT assume, infer, or guess any information.
# # 5. Match extracted values to the closest keyword from the list below.
# # 6. If the customer mentions multiple values, keep the LATEST one.
# # 7. If the message contains NO loan-related information, return an empty JSON object: {{}}
# # 8. If the customer mentions age, map it to dateOfBirth, and vice-versa Do NOT calculate the year..
# # 9. If the customer says **"No"**, **"I don't have them"**, or **"Not now"** regarding documents, you MUST extract **"False"** for the document keys.
# # 10. follow 12 hour time format only when return output in time .

# # ### Keywords (Extract values for these ONLY): 
# # **Loan Details**: bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations
# # **Work Details**: companyName, designation, salary
# # **Personal Details**: name, dateOfBirth
# # **Property Details**: propertyMarketValue, propertyPincode, propertyLocation
# # **Documents**: adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy
# # **Meeting Details**: meetingDate, meetingTime

# # ### Output Format:
# # A single, flat JSON object. Do NOT output "NONE".
# # If no data is found, output an empty JSON object: {{}}

# # ### Important:
# # - Output ONLY the JSON object.
# # - Do NOT add explanations, notes, or extra text.
# # """
    
# #     prompt = f"{extraction_rules}\n\nCollected data so far: {known_str}\nCustomer's LATEST message: {customer_input}\n\nReturn ONLY JSON:"

# #     try:
# #         # Use Gemini if available, otherwise fall back to wizard
# #         if GEMINI_AVAILABLE and gemini_llm:
# #             print("🤖 Using Gemini extraction...")
# #             response = gemini_llm.invoke(prompt)
# #             raw_output = str(response.content).strip()
# #         else:
# #             print("🤖 Using Wizard extraction (fallback)...")
# #             raw_output = get_followup_question(prompt)
        
# #         # Cleanup Markdown (from gemini_extraction.py)
# #         raw_output = re.sub(r"^```json", "", raw_output, flags=re.MULTILINE)
# #         raw_output = re.sub(r"^```", "", raw_output, flags=re.MULTILINE)
        
# #         if not raw_output.startswith("{") or not raw_output.endswith("}"):
# #             json_match = re.search(r"\{[\s\S]*\}", raw_output)
# #             raw_output = json_match.group(0) if json_match else "{}"
        
# #         # Parse JSON
# #         raw_extracted = {}
# #         try:
# #             parsed_json = json.loads(raw_output)
# #             if parsed_json:
# #                 raw_extracted = {
# #                     clean_key(k): str(v).strip() 
# #                     for k, v in parsed_json.items() 
# #                     if str(v).strip().lower() not in ["none", "", "n/a"]
# #                 }
# #         except json.JSONDecodeError:
# #             pass
        
# #         # Post-processing: Extract pincode from location (from gemini_extraction.py)
# #         if "propertyLocation" in raw_extracted and "propertyPincode" not in raw_extracted:
# #             location_val = raw_extracted["propertyLocation"]
# #             pincode_match = re.search(r"\b(\d{6})\b", location_val)
# #             if pincode_match:
# #                 pincode = pincode_match.group(1)
# #                 raw_extracted["propertyPincode"] = pincode
# #                 raw_extracted["propertyLocation"] = location_val.replace(pincode, "").strip(" -.,")
        
# #         # Document Inference (from gemini_extraction.py)
# #         doc_keys = ["adharCard", "panCard", "salarySlip", "bankStatement6Months", "saleDeedCopy"]
# #         if "documents" in raw_extracted or "all documents" in customer_input.lower():
# #             for k in doc_keys:
# #                 if k not in raw_extracted:
# #                     raw_extracted[k] = "Yes (Inferred)"
        
# #         # Validation Logic (from gemini_extraction.py)
# #         validated = {}
# #         invalid_entries = {}
        
# #         # Get current data for cross-validation
# #         current_data = {reverse_map.get(k, k): v.get('parsed') for k, v in conversation_summary.items() if v.get('parsed')}
        
# #         raw_sanction = raw_extracted.get("sanctionAmount", current_data.get("sanctionAmount", ""))
# #         raw_outstanding = raw_extracted.get("outstandingAmount", "")
# #         raw_emi = raw_extracted.get("EMI", "")
        
# #         sanction_amount = parse_amount(str(raw_sanction)) if raw_sanction else None
# #         outstanding_amount = parse_amount(str(raw_outstanding)) if raw_outstanding else None
# #         emi_amount = parse_amount(str(raw_emi)) if raw_emi else None
        
# #         for key, val in raw_extracted.items():
# #             cleaned_value = val.strip().strip('\"')
# #             invalid = False
            
# #             # Field-specific regex validation (from gemini_extraction.py)
# #             if key in ["companyName", "designation", "name", "bankName", "loanType", "propertyType", "propertyLocation", "employmentType", "otherObligations"]:
# #                 invalid = not re.search(r"[A-Za-z0-9]", cleaned_value)
# #             elif key in ["sanctionAmount", "EMI", "tenure", "salary", "propertyMarketValue", "outstandingAmount"]:
# #                 invalid = not re.search(r"(\d|lakh|lakhs|crore|cr|k|thousand|year|month)", cleaned_value.lower())
# #                 # Logic Checks (cross-validation)
# #                 if key == "outstandingAmount" and not invalid and sanction_amount and outstanding_amount:
# #                     if outstanding_amount > sanction_amount: 
# #                         invalid = True
# #                         print(f"⚠️ Outstanding ({outstanding_amount}) > Sanctioned ({sanction_amount}) - Invalid")
# #                 if key == "EMI" and not invalid and sanction_amount and emi_amount:
# #                     if emi_amount > sanction_amount: 
# #                         invalid = True
# #                         print(f"⚠️ EMI ({emi_amount}) > Sanctioned ({sanction_amount}) - Invalid")
# #             elif key == "rateOfInterest":
# #                 match = re.search(r"(\d+(\.\d+)?)", cleaned_value)
# #                 if match and 0 < float(match.group(1)) <= 50: 
# #                     cleaned_value = match.group(1)
# #                 else: 
# #                     invalid = True
# #             elif key == "CIBILScore":
# #                 match = re.search(r"\b(\d{3,4})\b", cleaned_value)
# #                 if match and 300 <= int(match.group(1)) <= 900: 
# #                     cleaned_value = match.group(1)
# #                 else: 
# #                     invalid = True
# #             elif key in ["dateOfBirth", "age"]:
# #                 invalid = not re.search(r"(\d{2,4}|year|years|old|dec|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov)", cleaned_value.lower())
# #             elif key in ["propertyPincode", "pincode"]:
# #                 match = re.search(r"\b(\d{6})\b", cleaned_value)
# #                 if match: 
# #                     cleaned_value = match.group(1)
# #                 else: 
# #                     invalid = True
# #             elif key in ["adharCard", "panCard", "salarySlip", "saleDeedCopy"]:
# #                 invalid = not re.search(r"[A-Za-z]", cleaned_value)
# #             elif key == "meetingDate":
# #                 invalid = not re.search(r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|next|coming)", cleaned_value.lower())
# #             elif key == "meetingTime":
# #                 invalid = not re.search(r"(\d|am|pm|noon|morning|afternoon|evening|night)", cleaned_value.lower())
            
# #             if not invalid:
# #                 validated[key] = cleaned_value
# #             else:
# #                 invalid_entries[key] = val
# #                 print(f"⚠️ Invalid field: {key} = {val}")
        
# #         # Convert Gemini field names back to system field names
# #         system_validated = {}
# #         for gemini_field, value in validated.items():
# #             system_field = GEMINI_TO_SYSTEM_FIELD_MAP.get(gemini_field, gemini_field)
# #             # Only include fields that were requested
# #             if system_field in missing_fields:
# #                 system_validated[system_field] = value
        
# #         return system_validated
        
# #     except json.JSONDecodeError as e:
# #         print(f"⚠️ JSON parse error: {e}")
# #         return {}
# #     except Exception as e:
# #         print(f"⚠️ Extraction failed: {e}")
# #         import traceback
# #         traceback.print_exc()
# #         return {}


# # def validate_llm_field(field_name: str, value, conversation_summary: dict, original_input: str = ""):
# #     """
# #     Validate and convert LLM-extracted field values.
# #     Returns (is_valid, processed_value) tuple.
# #     """
# #     if value is None:
# #         return False, None
    
# #     try:
# #         # Numeric validations
# #         if field_name == "Salary":
# #             val = float(value)
# #             return (val > 5000), val
        
# #         elif field_name == "EMI":
# #             val = float(value)
# #             return (val >= 500), val
        
# #         elif field_name == "Sanctioned Amount":
# #             val = float(value)
# #             if val <= 0:
# #                 return False, None
# #             # Check against existing Outstanding
# #             out = conversation_summary.get("Outstanding", {}).get("parsed")
# #             if out and val < out:
# #                 print(f"⚠️ LLM: Sanctioned amount (₹{val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}).")
# #                 return False, None
# #             return True, val
        
# #         elif field_name == "Outstanding":
# #             val = float(value)
# #             if val <= 0:
# #                 return False, None
# #             # Check against existing Sanctioned Amount
# #             sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
# #             if sanc and val > sanc:
# #                 print(f"⚠️ LLM: Outstanding (₹{val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}).")
# #                 return False, None
# #             return True, val
        
# #         elif field_name == "Property Value":
# #             val = float(value)
# #             return (val >= 0), val
        
# #         elif field_name == "ROI":
# #            val = float(value)
# #            return (1.0 <= val <= 25.0), val
        
# #         elif field_name == "Tenure":
# #             val = int(float(value))
# #             return (1 <= val <= 30), val

# #         # elif field_name == "Job Tenure":
# #         #     try:
# #         #         val = int(float(value))
# #         #     except:
# #         #         return False, None

# #         #     # Acceptable range
# #         #     is_valid_range = (1 <= val <= 30)

# #         #     # Keywords that indicate job tenure (NOT total experience)
# #         #     tenure_keywords = [
# #         #         "job tenure", "current job", "years in current job",
# #         #         "tenure", "current company", "current employer",
# #         #         "same company", "job stability", "for"
# #         #     ]

# #         #     # Check if the user actually mentioned job tenure-like info
# #         #     mentioned_in_input = any(k in original_input.lower() for k in tenure_keywords)

# #         #     if is_valid_range:
# #         #         if not mentioned_in_input:
# #         #             print(f"⚠️ LLM Job Tenure '{val}' rejected: not mentioned in user input.")
# #         #             return False, None

# #         #     return is_valid_range, val

# #         elif field_name == "EMIs Paid":
# #             val = int(float(value))
# #             return (val >= 0), val
        
# #         # Text validations
# #         elif field_name == "Customer Name":
# #             validated = validate_full_name(str(value), silent=True)
# #             return (validated is not None), validated
        
# #         elif field_name == "DOB":
# #             # 1. Check if DOB keywords were present in the original input
# #             dob_keywords = ["dob", "date of birth", "born on", "birth date", "age"]
# #             is_mentioned_in_input = any(kw in original_input.lower() for kw in dob_keywords)

# #             # If the user did not mention DOB or Age, reject the LLM's guess
# #             if not is_mentioned_in_input:
# #                 print(f"⚠️ LLM DOB/Age rejected: keyword not explicitly mentioned in input.")
# #                 return False, None
            
# #             # 2. Proceed with the actual validation (which now handles age input from Step 1)
# #             validated = validate_dob(str(value), silent=True)
            
# #             if validated is None:
# #                 # Validation failed - show detailed error (and possibly reject the LLM output)
# #                 validate_dob(str(value), silent=False)
# #                 return False, None
            
# #             return True, validated

# #         elif field_name == "Pincode":
# #             # CRITICAL: Pincode must be EXACTLY in the original input
# #             # Don't allow LLM to invent/complete pincodes
# #             val_str = str(value).strip()
# #             if not validate_pincode(val_str):
# #                 return False, None
# #             # Check if the exact pincode appears in the original input
# #             if val_str not in original_input:
# #                 print(f"⚠️ LLM pincode {val_str} not found in input. Rejecting.")
# #                 return False, None
# #             return True, val_str
        
# #         elif field_name == "Bank":
# #             val = str(value).strip().upper()
# #             return (len(val) > 1 and len(val.split()) <= 3), val
        
# #         elif field_name == "Company":
# #             val = str(value).strip().title()
# #             return (len(val) >= 2 and len(val.split()) <= 5), val
        
# #         # Inside validate_llm_field (around line 431)

# #         elif field_name == "Property Type":
# #             val = str(value).strip().title()
# #             valid_types = ["apartment", "villa", "independent house", "flat", "house", "residential", "commercial"]
# #             val_lower = val.lower() 
            
# #             is_valid_type = any(t in val_lower for t in valid_types)
            
# #             if is_valid_type:
# #                 is_mentioned_in_input = any(t in original_input.lower() for t in valid_types)
                
# #                 if not is_mentioned_in_input:
# #                     print(f"⚠️ LLM Property Type '{val}' rejected: not mentioned in input.")
# #                     return False, None
            
# #             return is_valid_type, val
        
# #         elif field_name == "Other Loan Status":
# #             val = str(value).lower()
# #             return val in ["yes", "no"], val
        
# #         elif field_name == "Meeting Date":
# #             # Validate meeting date (date only, no time)
# #             val_str = str(value).strip()
# #             if not val_str:
# #                 return False, None
            
# #             # Accept common date formats
# #             if any(word in val_str.lower() for word in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "tomorrow", "next", "today", "nov", "dec", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct"]):
# #                 return True, val_str
            
# #             # Try to validate it's a date
# #             try:
# #                 cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', val_str, flags=re.IGNORECASE)
# #                 dt = parser.parse(cleaned, fuzzy=True, dayfirst=False)
# #                 return True, val_str  # Return original format, not reformatted
# #             except:
# #                 return False, None
        
# #         elif field_name == "Meeting Time":
# #             # Validate meeting time (time only, no date)
# #             val_str = str(value).strip()
# #             if not val_str:
# #                 return False, None
            
# #             # Accept common time formats
# #             if re.search(r'\d+\s*(?:am|pm|AM|PM|:)', val_str, re.IGNORECASE) or any(word in val_str.lower() for word in ["morning", "afternoon", "evening", "noon"]):
# #                 return True, val_str
            
# #             return False, None
        
# #         # Default: accept any non-empty value
# #         return True, value
        
# #     except (ValueError, TypeError):
# #         return False, None


# # # ---------------------
# # # Helper functions (existing)
# # # ---------------------

# # def extract_number_from_text(text: str, numeric_type="money") -> float:
# #     text = text.lower().replace(",", "").strip()
# #     text_cleaned = text.lower().replace("₹", "").replace("$", "").replace("usd", "").replace("inr", "").replace("gbp", "").replace("rs", "").replace("rupees", "").replace(",", "").strip()
    
# #     if re.search(r'negative|minus|\-|below zero|less than zero', text_cleaned):
# #         return None

# #     number = None
# #     unit = None

# #     match = re.search(r"(\d+(\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|l|crore|cr|crs)?", text_cleaned)
# #     if match:
# #         try:
# #             number = float(match.group(1))
# #             unit = match.group(3)
# #         except ValueError:
# #             return None
# #     else:
# #         words_only = re.sub(r'[^a-z\s]', '', text.lower()) 
# #         try:
# #             if not words_only.strip():
# #                 return None
# #             number = float(w2n.word_to_num(words_only))
# #             unit = None
# #         except:
# #             return None

# #     if number is None or number < 0:
# #         return None

# #     if numeric_type == "money" and unit:
# #         if unit in ["k", "thousand"]:
# #             number *= 1_000
# #         elif unit in ["lakh", "lakhs", "lac", "l"]:
# #             number *= 100_000
# #         elif unit in ["crore", "crores", "cr"]:
# #             number *= 10_000_000

# #     if numeric_type in ["plain"]: 
# #         return int(number)
# #     elif numeric_type in ["roi"]: 
# #         return float(number)

# #     return number

# # def validate_pincode(pin_str):
# #     try:
# #         return bool(re.fullmatch(r"\d{6}", str(int(float(pin_str)))))
# #     except:
# #         return False

# # def validate_full_name(name_str: str, silent=False):
# #     name_str = name_str.strip()
# #     words = name_str.split()
# #     if len(words) < 2:
# #         if not silent:
# #             print("Agent: Please provide both first and last name.")
# #         return None
# #     if any(len(w.replace('.', '')) < 2 for w in words):
# #         if not all(len(w) == 2 and w.endswith('.') for w in words[:-1]) and len(words[-1]) < 2:
# #             if not silent:
# #                 print("Agent: Please enter a valid full name (not initials only).")
# #             return None
# #     for word in words:
# #         if not all(ch.isalpha() or ch in ["-", "'", "."] for ch in word):
# #             if not silent:
# #                 print("Agent: Name can only contain letters, hyphens, apostrophes, or dots.")
# #             return None
# #     return " ".join(w.capitalize() for w in words)

# # def validate_dob(dob_str, silent=False):
# #     dob_str = dob_str.lower().strip()
    
# #     # Check for direct age input (e.g., "30" or "i am 30")
# #     age_match = (
# #         re.search(r"\b(?:i\s*am|i'm|my\s*age\s*is|age\s*is)\s*(\d{1,2})\b", dob_str, flags=re.IGNORECASE)
# #         or
# #         re.search(r"\b(\d{1,2})\s*(?:years?\s*old|years?|y\.o\.)\b", dob_str, flags=re.IGNORECASE)
# #     )
    
# #     if age_match:
# #         try:
# #             age = int(age_match.group(1))
# #             now = datetime.now()
            
# #             # Calculate approximate DOB: assume birthday has passed this year
# #             dt = now.replace(year=now.year - age) 
            
# #             # Validate age range (18-60)
# #             if age < 18:
# #                 if not silent and not getattr(validate_dob, "printed", False):
# #                     print("Agent: You must be at least 18 years old.")
# #                     validate_dob.printed = True
# #                 return None
# #             if age > 60:
# #                 if not silent and not getattr(validate_dob, "printed", False):
# #                     print("Agent: Age must be below 60. Therefore, you are not eligible.")
# #                     validate_dob.printed = True
# #                 return None
            
# #             return dt.strftime("%d-%m-%Y")

# #         except Exception:
# #             pass # Continue to date parsing if age calculation fails

# #     # --- Original Date Parsing Logic Starts Here ---
# #     dob_str = re.sub(r"(?:my\s*dob\s*is|my\s*date\s*of\s*birth\s*is|i\s*was\s*born\s*on|dob\s*is|date\s*of\s*birth\s*is|it'?s|it\s*is|co[-\s_]*applicant'?s?\s*dob\s*is|my\s*co[-\s_]*applicant'?s?\s*dob\s*is|born|on|date\s*of\s*birth)\s*", "", dob_str, flags=re.IGNORECASE)
# #     dob_str = re.sub(r'(\d+)(st|nd|rd|th)\b', r'\1', dob_str)
# #     dob_str = re.sub(r'[^a-zA-Z0-9\s/.-]', ' ', dob_str)
# #     dob_str = re.sub(r'\s+', ' ', dob_str).strip()
# #     try:
# #         dt = parser.parse(dob_str, dayfirst=True, fuzzy=True)
# #         now = datetime.now()
# #         if dt > now:
# #             if dt.year > now.year and dt.year < now.year + 10:
# #                 dt = dt.replace(year=dt.year - 100)
# #             else:
# #                 if not silent and not getattr(validate_dob, "printed", False):
# #                     print("Agent: The date of birth cannot be in the future.")
# #                     validate_dob.printed = True
# #                 return None
# #         age = (now - dt).days // 365
# #         if age < 18:
# #             if not silent and not getattr(validate_dob, "printed", False):
# #                 print("Agent: You must be at least 18 years old.")
# #                 validate_dob.printed = True
# #             return None
# #         if age > 60:
# #             if not silent and not getattr(validate_dob, "printed", False):
# #                 print("Agent: Age must be below 60. Therefore, you are not eligible.")
# #                 validate_dob.printed = True
# #             return None
# #         return dt.strftime("%d-%m-%Y")
# #     except Exception:
# #         if not silent and not getattr(validate_dob, "printed", False):
# #             print("Agent: Please enter a valid date of birth (e.g., 14-03-1990 or 14th March 1990).")
# #             validate_dob.printed = True
            
# #         return None

# # def is_numeric_value(value):
# #     return isinstance(value, (int, float))

# # def format_field_list_natural(field_list):
# #     if not field_list:
# #         return ""
# #     if len(field_list) == 1:
# #         return f"{field_list[0]}"
# #     last = field_list[-1]
# #     rest = field_list[:-1]
# #     return ', '.join([f"{f}" for f in rest]) + f", and {last}"

# # def number_to_indian_words(num):
# #     """
# #     Convert a number to Indian number system words
# #     (supports up to crores)
# #     """
# #     if num == 0:
# #         return "zero"
    
# #     # Handle negative numbers
# #     if num < 0:
# #         return "minus " + number_to_indian_words(abs(num))
    
# #     # Define words for numbers
# #     ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
# #     teens = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", 
# #              "sixteen", "seventeen", "eighteen", "nineteen"]
# #     tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    
# #     def convert_below_hundred(n):
# #         if n == 0:
# #             return ""
# #         elif n < 10:
# #             return ones[n]
# #         elif n < 20:
# #             return teens[n - 10]
# #         else:
# #             return tens[n // 10] + (" " + ones[n % 10] if n % 10 != 0 else "")
    
# #     def convert_below_thousand(n):
# #         if n == 0:
# #             return ""
# #         elif n < 100:
# #             return convert_below_hundred(n)
# #         else:
# #             return ones[n // 100] + " hundred" + (" " + convert_below_hundred(n % 100) if n % 100 != 0 else "")
    
# #     # Indian number system: crore, lakh, thousand, hundred
# #     if num >= 10000000:  # Crores
# #         crore_part = num // 10000000
# #         remainder = num % 10000000
# #         result = convert_below_hundred(crore_part) + " crore"
# #         if remainder > 0:
# #             result += " " + number_to_indian_words(remainder)
# #         return result.strip()
    
# #     elif num >= 100000:  # Lakhs
# #         lakh_part = num // 100000
# #         remainder = num % 100000
# #         result = convert_below_hundred(lakh_part) + " lakh"
# #         if remainder > 0:
# #             result += " " + number_to_indian_words(remainder)
# #         return result.strip()
    
# #     elif num >= 1000:  # Thousands
# #         thousand_part = num // 1000
# #         remainder = num % 1000
# #         result = convert_below_hundred(thousand_part) + " thousand"
# #         if remainder > 0:
# #             result += " " + number_to_indian_words(remainder)
# #         return result.strip()
    
# #     elif num >= 100:  # Hundreds
# #         return convert_below_thousand(num)
    
# #     else:
# #         return convert_below_hundred(num)


# # def format_money_in_words(amount):
# #     """
# #     Format money amount in Indian words with proper structure
# #     """
# #     if amount == 0:
# #         return "zero rupees"
    
# #     # Round to nearest integer for word conversion
# #     amount_int = int(round(amount))
    
# #     words = number_to_indian_words(amount_int)
# #     return f"rupees {words}"


# # def get_filled_ack_summary(fields_filled, conversation_summary):
# #     """
# #     Updated version with number-to-words conversion
# #     """
# #     ack_parts = []
    
# #     for fk in fields_filled:
# #         value = conversation_summary[fk]["parsed"]
        
# #         if fk == "Other Loan Status":
# #             part = f"Other Loan Status as {'Yes' if value == 'yes' else 'No'}"
# #         elif value in ["N/A", "Unknown"]:
# #             part = f"marked {fk} as unknown"
# #         elif isinstance(value, (int, float)):
# #             if fk in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value"]:
# #                 # Convert to words
# #                 words = number_to_indian_words(int(value))
# #                 part = f"{fk} as {words} rupees"
# #             elif fk == "ROI":
# #                 original_value = value
# #                 if value >= 100:
# #                     value = value / 100
# #                 elif value > 25:
# #                     value = value / 10
# #                 value = round(value, 2)
# #                 part = f"Interest Rate as {value}%"
# #             elif fk in ["Tenure", "EMIs Paid"]:
# #                 # Convert years/numbers to words
# #                 words = number_to_indian_words(int(value))
# #                 if fk == "EMIs Paid":
# #                     part = f"{fk} as {words}"
# #                 else:
# #                     part = f"{fk} as {words} years"
# #             else:
# #                 part = f"{fk} noted"
# #         else:
# #             part = f"{fk} as {value}"
        
# #         ack_parts.append(part)

# #     if not ack_parts:
# #         return "Acknowledged."
# #     if len(ack_parts) == 1:
# #         return f"Understood, {ack_parts[0]}."

# #     last_part = ack_parts[-1]
# #     other_parts = ack_parts[:-1]
    
# #     summary = "Understood " + ', '.join(other_parts) + f", and {last_part}."
# #     return summary

# # def implicit_ack(fields_filled, conversation_summary, missing_required):
# #     ack_summary = get_filled_ack_summary(fields_filled, conversation_summary)
# #     num_remaining = len(missing_required)
    
# #     if num_remaining == 0:
# #         final_message = ack_summary.replace('.', '')
# #     else:
# #         fields_str = format_field_list_natural(missing_required)
        
# #         if num_remaining == 1 and missing_required[0] in ["EMI", "Sanctioned Amount", "Outstanding", "Salary"]:
# #             transition_phrase = f"Now, can you provide your {missing_required[0].lower()}?"
# #         elif num_remaining == 1:
# #             transition_phrase = f"Moving on, what about your {missing_required[0].lower()}?"
# #         else:
# #             transition_phrase = f"To continue, please share your {fields_str}."

# #         final_message = ack_summary.replace('.', '') + f". {transition_phrase}"

# #     print(f"Agent: {final_message}")

# # def llm_fallback(text: str, missing_fields_list: list = None):
# #     try:
# #         response = get_followup_question(f"The customer said: '{text}'. Can you provide a concise, single-sentence response/next question to keep the conversation going? Focus on the main topic.")
        
# #         if missing_fields_list:
# #             fields_str = format_field_list_natural(missing_fields_list)
# #             response += f" Now, let's get back to your application. Could you please share your {fields_str}?"
# #         return response
# #     except Exception:
# #         return "I'm sorry, I didn't quite catch that. Could you please rephrase or focus on the requested details?"


# # # ---------------------
# # # HYBRID DETECTION: Regex + LLM Fallback
# # # ---------------------

# # def detect_multiple_answers_regex(text: str, conversation_summary: dict, current_fields: set = None):
# #     """
# #     Existing regex-based detection - optimized version
# #     """
# #     detected = {}
# #     txt = text.strip()
# #     tl = txt.lower()
# #     current_fields = current_fields or set()

# #     # ROI detection (Enhanced with boundary checks)
# #     m_roi = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|p\.a\.|per\s*annum)\b", txt, re.IGNORECASE)
# #     if not m_roi:
# #         # More specific pattern with word boundaries to avoid partial matches
# #         m_roi = re.search(r"\b(?:roi|interest\s*rate|rate\s*of\s*interest|rate)\s*(?:is|:)?\s*(\d+(?:\.\d+)?)\b", txt, re.IGNORECASE)
# #     if m_roi:
# #         try:
# #             val = float(m_roi.group(1))
# #             if 1.0 <= val <= 25.0:
# #                 detected["ROI"] = val
# #         except ValueError:
# #             pass

# #     # EMIs Paid
# #     m_emis_paid = re.search(
# #         r"\b(?:i\s*have\s*|we\s*have\s*)?(?:paid|completed|done|over|finished)\s+(?P<num_val>\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)\s*(?:months?|emis?|installments?)?\b",
# #         tl,
# #         re.IGNORECASE
# #     )
# #     if m_emis_paid:
# #         val = m_emis_paid.group("num_val").lower()
# #         try:
# #             detected["EMIs Paid"] = int(val) if val.isdigit() else w2n.word_to_num(val)
# #         except Exception:
# #             pass
    
# #     # EMI Amount
# #     m_emi = re.search(
# #         r"\b(?:monthly\s+emi|emi\s+amount|installment\s+amount|emi|monthly\s*outgo)\b\s*(?:is|of|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)\b",
# #         tl,
# #         re.IGNORECASE
# #     )
# #     if m_emi:
# #         val = extract_number_from_text(m_emi.group(1), "money")
# #         if val is not None and val >= 500:
# #             detected["EMI"] = val

# #     # Sanctioned Amount (with cross-validation)
# #     m_sanc = re.search(r"(?:sanctioned|loan\s*amount|original\s*loan)\s*(?:amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
# #     if m_sanc:
# #         sanctioned_val = extract_number_from_text(m_sanc.group(1), "money")
# #         if sanctioned_val is not None:
# #             # Check against existing Outstanding in conversation_summary
# #             out = conversation_summary.get("Outstanding", {}).get("parsed")
# #             if out and sanctioned_val < out:
# #                 print(f"⚠️ Warning: Sanctioned amount (₹{sanctioned_val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}). Please verify.")
# #             else:
# #                 detected["Sanctioned Amount"] = sanctioned_val

# #     # Outstanding / Balance (with cross-validation)
# #     m_out = re.search(r"(?:outstanding|balance|due|remaining)\s*(?:loan|rupees|amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
# #     if m_out:
# #         out_val = extract_number_from_text(m_out.group(1), "money")
# #         if out_val is not None:
# #             # Check against existing Sanctioned Amount in conversation_summary
# #             sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
# #             if sanc and out_val > sanc:
# #                 print(f"⚠️ Warning: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please verify.")
# #             else:
# #                 detected["Outstanding"] = out_val
    
# #     # CRITICAL: Cross-validation when BOTH are detected in the SAME input
# #     if "Sanctioned Amount" in detected and "Outstanding" in detected:
# #         sanc_val = detected["Sanctioned Amount"]
# #         out_val = detected["Outstanding"]
        
# #         if out_val > sanc_val:
# #             print(f"⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
# #             print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance.")
# #             # Remove both from detected - user needs to re-enter
# #             del detected["Sanctioned Amount"]
# #             del detected["Outstanding"]

# #     # Property Value
# #     m_prop = re.search(r"(?:property|market\s*value|valuation|estimated\s*value)\s*(?:value)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
# #     if m_prop:
# #         pv = extract_number_from_text(m_prop.group(1), "money")
# #         if pv is not None:
# #             detected["Property Value"] = pv

# #     # Pincode
# #     m_pin = re.search(r"\b(\d{6})\b", txt)
# #     if m_pin and validate_pincode(m_pin.group(1)):
# #         is_money_context = re.search(r"rupees|lakh|crore|k|thousand|lakhs", tl)
# #         if not is_money_context:
# #             detected["Pincode"] = m_pin.group(1)

# #     # Salary / Monthly Income
# #     m_sal = re.search(r"(?:salary|monthly\s*income|take[- ]*home|earning|income\s*per\s*month)\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
# #     if m_sal:
# #         sal = extract_number_from_text(m_sal.group(1), "money")
# #         if sal is not None and sal > 5000:
# #             detected["Salary"] = sal
            
# #     # Bank detection
# #     m_bank = re.search(r"(?:bank|loan\s*from|current\s*bank|lender|i have taken loan from the)\s*(?:name)?\s*(?:is|:)?\s*([A-Za-z&\s.]{2,40}?)(?:\s+and|\s+emi|,|\.|$)", txt, re.IGNORECASE)
# #     if m_bank:
# #         detected["Bank"] = m_bank.group(1).strip().upper()
# #     else:
# #         m_bank2 = re.search(r"\b(KOTAK|AXIS|PNB|BOB|IDBI|HDFC|ICICI|SBI|YES BANK|BAJAJ)\b", txt, re.IGNORECASE)
# #         if m_bank2:
# #             detected["Bank"] = m_bank2.group(0).strip().upper()

# #     # Name detection
# #     m_name = re.search(r"(?:my\s*name\s*is|i\s*am|this\s*is|name\s*is|name:)\s+([A-Za-z.'-]+(?:\s+[A-Za-z.'-]+)+)", txt, re.IGNORECASE)
# #     if m_name:
# #         validated_name = validate_full_name(m_name.group(1).strip(), silent=True)
# #         if validated_name:
# #             detected["Customer Name"] = validated_name

# #     # DOB detection (with validation)
# #     validated_dob = validate_dob(txt, silent=True)
# #     if validated_dob:
# #         detected["DOB"] = validated_dob
# #     else:
# #         # Check if DOB was attempted but failed validation
# #         dob_keywords = ["dob", "date of birth", "born on", "birth date"]
# #         has_date_pattern = bool(re.search(r'\d{1,2}[-/.\s]\d{1,2}[-/.\s]\d{2,4}', txt))
        
# #         if any(kw in tl for kw in dob_keywords) or has_date_pattern:
# #             # User tried to provide DOB but it failed validation
# #             # Re-run with silent=False to show the error message
# #             validate_dob(txt, silent=False)
    
# #     # Appointment detection (Enhanced with time parsing)
# #     m_appt = re.search(r"(?:next|this|on)?\s*(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow)\s*(?:at)?\s*(\d{1,2}(?::\d{2})?)\s*(?:am|pm)?", txt, re.IGNORECASE)
# #     if not m_appt:
# #         # Try date format: "13th nov", "nov 13", etc. with time
# #         m_appt = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}(?::\d{2})?)\s*(am|pm)?", txt, re.IGNORECASE)
# #         if m_appt:
# #             day = m_appt.group(1)
# #             month = m_appt.group(2).title()
# #             time = m_appt.group(3)
# #             am_pm = m_appt.group(4).upper() if m_appt.group(4) else "PM"
# #             detected["Appointment"] = f"{day} {month} {time} {am_pm}"
# #     else:
# #         day = m_appt.group(1).title()
# #         time = m_appt.group(2)
# #         am_pm = re.search(r"pm", txt, re.IGNORECASE).group(0).upper() if re.search(r"pm", txt, re.IGNORECASE) else "AM"
# #         detected["Appointment"] = f"{day} at {time} {am_pm}".replace("Am", "AM").replace("Pm", "PM")
    
# #     # Tenure detection (simplified - Job Tenure and Total Experience removed)
# #     if "Tenure" in current_fields or re.search(r"(?:loan\s*)?tenure|loan\s*period|loan\s*duration", txt, re.IGNORECASE):
# #         m_ten_y = re.search(r"(\d+)\s*(?:years|yrs|year|y)\b", txt, re.IGNORECASE)
# #         if m_ten_y:
# #             tenure_val = int(m_ten_y.group(1))
# #             if 1 <= tenure_val <= 30:
# #                 detected["Tenure"] = tenure_val

# #     # Company detection
# #     m_comp = re.search(r"(?:working\s*at|work\s*at|employed\s*at|company\s*is|employer\s*name\s*is)\s+([A-Za-z0-9&\s.]{2,40}?)(?:\s+and|\s+with|\s+total|,|\.|$)", txt, re.IGNORECASE)
# #     if m_comp:
# #         company_name = m_comp.group(1).strip()
# #         company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
# #         if len(company_name.split()) <= 5 and len(company_name) >= 1:
# #             detected["Company"] = company_name.title()

# #     # Other loan status
# #     if re.search(r"\b(yes|yep|yeah|ya|ok|okay|sure|of course|i am interested)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
# #         detected["Other Loan Status"] = "yes"
# #     elif re.search(r"\b(no|nah|nope|i dont have|i don't have|i do not have|none|nothing|not having)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
# #         detected["Other Loan Status"] = "no"

# #     return detected


# # def detect_multiple_answers(text: str, conversation_summary: dict, current_fields: set = None):
# #     """
# #     HYBRID APPROACH: Regex first, then LLM fallback for missing fields
# #     """
# #     detected = {}
# #     current_fields = current_fields or set()
    
# #     # STAGE 1: Fast regex extraction
# #     detected = detect_multiple_answers_regex(text, conversation_summary, current_fields)
    
# #     # STAGE 2: LLM fallback for missing current fields
# #     # Only use LLM if:
# #     # - There are current fields we're looking for
# #     # - We didn't find them all with regex
# #     # - The input is substantial enough (not just "yes" or a number)
    
# #     missing_current = current_fields - set(detected.keys())
    
# #     if missing_current and len(text.split()) >= 3:  # At least 3 words for LLM
# #         print("🤖 Using LLM to extract additional fields...")
# #         llm_detected = llm_extract_fields(text, list(missing_current), conversation_summary)
        
# #         # Validate and merge LLM results
# #         for field, value in llm_detected.items():
# #             if field in missing_current:
# #                 is_valid, processed_value = validate_llm_field(field, value, conversation_summary, text)
# #                 if is_valid:
# #                     detected[field] = processed_value
# #                     print(f"✓ LLM extracted: {field} = {processed_value}")
    
# #     # STAGE 3: Final cross-validation for Sanctioned + Outstanding when both present
# #     if "Sanctioned Amount" in detected and "Outstanding" in detected:
# #         sanc_val = detected["Sanctioned Amount"]
# #         out_val = detected["Outstanding"]
        
# #         if out_val > sanc_val:
# #             print(f"\n⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
# #             print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance. They don't seem right.")
# #             # Remove both - user needs to re-enter with correct values
# #             del detected["Sanctioned Amount"]
# #             del detected["Outstanding"]
    
# #     return detected


# # # ---------------------
# # # ask_multi_fields (Modified to use hybrid detection)
# # # ---------------------
# # def ask_multi_fields(prompt: str, fields: dict, conversation_summary: dict, optional_subfields: set = None):
# #     optional_subfields = optional_subfields or set()
# #     required_fields = {k for k in fields.keys() if k not in optional_subfields}

# #     for k in fields.keys():
# #         if k not in conversation_summary:
# #             conversation_summary[k] = {"raw": None, "parsed": None}

# #     print(f"Agent: {prompt}")
    
# #     while True:
# #         all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
                    
# #         customer_input = input("Customer: ").strip()
# #         tl = customer_input.lower()

# #         if not customer_input:
# #             print("Agent: Please provide an answer.")
# #             continue

# #         if tl in ["exit", "stop", "quit", "no i am not interested", "i am not interested", "not interested", "bye", "no i don't have any",  "no i dont have any"]:
# #             print("Agent: Thank you for your time today. We respect your decision. Have a nice day ahead.")
# #             raise SystemExit()

# #         all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
        
# #         # 1. Check for "I Don't Know" / Skip Intent
# #         skip_keywords = ["i don't know", "i dont know", "don't remember", "forgot", "not sure", "don't have", "not relevant", "idk", "no i don't have any",  "no i dont have any"]
# #         if any(kw in tl for kw in skip_keywords) and all_missing_fields:
# #             skipped_field = list(all_missing_fields)[0]
# #             conversation_summary[skipped_field] = {"raw": customer_input, "parsed": "N/A"}
# #             fields_filled_in_turn = [skipped_field]
            
# #         else:
# #             # 2. HYBRID DETECTION: Process with regex + LLM
# #             detected = detect_multiple_answers(customer_input, conversation_summary, current_fields=all_missing_fields)
# #             fields_filled_in_turn = []
# #             for fk in fields.keys():
# #                 if fk in detected and conversation_summary[fk].get("parsed") is None:
# #                     conversation_summary[fk] = {"raw": customer_input, "parsed": detected[fk]}
# #                     fields_filled_in_turn.append(fk)

# #             # 3. Single-Field Parsing (Contextual Bare Answer Handling)
# #             if not fields_filled_in_turn and not any(kw in tl for kw in skip_keywords):
# #                 for fk in all_missing_fields:
# #                     if conversation_summary[fk]["parsed"] is not None:
# #                         continue

# #                     meta = fields[fk]
# #                     ftype = meta.get("type", "text")

# #                     if ftype == "numeric":
# #                         is_bare_number_input = bool(re.fullmatch(r"([0-9\.,]+\s*(?:k|thousand|lakh|lac|l|crore|cr|crs)?)\s*", customer_input, re.IGNORECASE))
# #                         if is_bare_number_input or (len(customer_input.split()) < 3 and re.search(r"(\d+|one|two|...|hundred)", customer_input, re.IGNORECASE)):
                            
# #                             num = extract_number_from_text(customer_input, meta.get("numeric_type", "money"))
                            
# #                             # Cross-Validation Checks
# #                             if fk == "Outstanding":
# #                                 sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
# #                                 if sanc and num and num > sanc:
# #                                     print(f"Agent: Outstanding amount (₹{num:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please provide a valid outstanding amount.")
# #                                     continue
# #                             elif fk == "Sanctioned Amount":
# #                                 out = conversation_summary.get("Outstanding", {}).get("parsed")
# #                                 if out and num is not None and num < out:
# #                                     print(f"Agent: Sanctioned Amount (₹{num:,.0f}) cannot be less than Outstanding amount (₹{out:,.0f}). Please provide a valid sanctioned amount.")
# #                                     continue
                            
# #                             if fk == "Tenure" and num is not None and (num < 1 or num > 30):
# #                                 print(f"Agent: Please provide a realistic value for {fk} in years (1-30).")
# #                                 continue
                            
# #                             if num is not None and num > 0:
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": num}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
                        
# #                     # Text/Validator fields
# #                     elif ftype == "text" or meta.get("validator") == validate_dob:
# #                         if meta.get("text_field") == "name":
# #                             validated = validate_full_name(customer_input, silent=True)
# #                             if validated:
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": validated}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
                        
# #                         elif meta.get("text_field") == "pincode":
# #                             m = re.search(r"\b(\d{6})\b", customer_input)
# #                             if m and validate_pincode(m.group(1)):
# #                                 p = m.group(1)
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": p}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
# #                             else:
# #                                 print("Agent: Please provide a valid 6-digit PIN code.")
# #                                 continue
                            
# #                         elif fk == "Property Type":
# #                             m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", customer_input, re.IGNORECASE)
# #                             if m:
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": m.group(1).title()}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
                            
# #                         elif fk == "Bank":
# #                             bank_name = customer_input.strip().upper()
# #                             if len(bank_name) > 1 and len(bank_name.split()) <= 3: 
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": bank_name}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
                        
# #                         elif fk == "Company":
# #                             company_name = customer_input.strip()
# #                             company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
# #                             if len(company_name.split()) <= 5 and len(company_name) >= 2:
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": company_name.title()}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break

# #                         elif fk == "DOB":
# #                             validated_dob = validate_dob(customer_input, silent=True)
# #                             if validated_dob:
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": validated_dob}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
# #                             else:
# #                                 # Show specific error message
# #                                 validate_dob(customer_input, silent=False)
# #                                 continue
                        
# #                     # Yes/no field
# #                     elif meta.get("type") == "yesno":
# #                         tl_yn = customer_input.lower()
# #                         if re.search(r"\b(yes|yep|yeah|ya)\b", tl_yn):
# #                             conversation_summary[fk] = {"raw": customer_input, "parsed": "yes"}
# #                             fields_filled_in_turn.append(fk)
# #                             break
# #                         elif re.search(r"\b(no|nah|nope)\b", tl_yn):
# #                             conversation_summary[fk] = {"raw": customer_input, "parsed": "no"}
# #                             fields_filled_in_turn.append(fk)
# #                             break

# #                     # Appointment field
# #                     elif meta.get("type") == "appointment":
# #                         try:
# #                             cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_input, flags=re.IGNORECASE)
# #                             dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
# #                             now = datetime.now()
                            
# #                             if dt.date() == now.date() and 'tomorrow' in cleaned_input.lower():
# #                                 dt = dt + timedelta(days=1)
                                
# #                             if dt <= now + timedelta(minutes=5):
# #                                 print("Agent: Please provide a date and time that is in the future. (e.g., Tomorrow 2 PM)")
# #                                 continue
                                
# #                             appt = dt.strftime("%d-%m-%Y %I:%M %p")
# #                             conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
# #                             fields_filled_in_turn.append(fk)
# #                             break
                            
# #                         except Exception:
# #                             if any(word in customer_input.lower() for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm", "nov", "dec", "jan"]):
# #                                 appt = customer_input.strip().title()
# #                                 conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
# #                                 fields_filled_in_turn.append(fk)
# #                                 break
# #                             pass

        
# #         # Re-check missing required fields
# #         missing_required = [k for k in required_fields if conversation_summary[k].get("parsed") is None]

# #         if not missing_required:
# #             if fields_filled_in_turn:
# #                 implicit_ack(fields_filled_in_turn, conversation_summary, []) 
# #             break

# #         # Acknowledgment for fields just filled
# #         if fields_filled_in_turn:
# #             implicit_ack(fields_filled_in_turn, conversation_summary, missing_required)
# #             continue
                
# #         # If nothing was filled -> LLM Fallback or validation error
# #         if not fields_filled_in_turn:
# #             text = customer_input.lower().strip()
# #             question_words = ["what", "why", "how", "when", "where", "who", "?"]
# #             required_keywords = [fld.replace("_", " ") for fld in missing_required]
# #             touches_field = any(kw in text for kw in required_keywords)
# #             oob_question = any(q in text for q in question_words)

# #             if touches_field:
# #                 print("Agent: Please provide a valid input.")
# #                 continue

# #             if oob_question:
# #                 llm_response = llm_fallback(customer_input, missing_fields_list=missing_required)
# #                 print(f"Agent: {llm_response}")
# #                 continue

# #             print("Agent: Please provide a valid input.")
# #             continue


# # # ---------------------
# # # NEW QUESTION-BASED WORKFLOW
# # # ---------------------
# # import random

# # # Define all 20 questions with their field mappings
# # QUESTION_BANK = [
# #     {
# #         "id": "q1",
# #         "question": "Which bank is your current loan with?",
# #         "field": "Bank",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q2",
# #         "question": "What is the monthly EMI you are currently paying?",
# #         "field": "EMI",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q3",
# #         "question": "Approximately how many EMIs have you already paid?",
# #         "field": "EMIs Paid",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q4",
# #         "question": "What was the Sanctioned Loan Amount?",
# #         "field": "Sanctioned Amount",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q5",
# #         "question": "How much is your current Outstanding Loan Balance?",
# #         "field": "Outstanding",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q6",
# #         "question": "What is the total loan tenure (in years)?",
# #         "field": "Tenure",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q7",
# #         "question": "What is your current Rate of Interest?",
# #         "field": "ROI",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q8",
# #         "question": "What is the PIN code of your property?",
# #         "field": "Pincode",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q9",
# #         "question": "What type of property is it (apartment, villa, independent house, etc.)?",
# #         "field": "Property Type",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q10",
# #         "question": "What is the approximate market value of your property?",
# #         "field": "Property Value",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q11",
# #         "question": "May I know your full name?",
# #         "field": "Customer Name",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q12",
# #         "question": "What is your Date of Birth?",
# #         "field": "DOB",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q13",
# #         "question": "What is the name of your current company?",
# #         "field": "Company",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q14",
# #         "question": "What is your monthly salary?",
# #         "field": "Salary",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q15",
# #         "question": "Do you currently have any other ongoing loans/obligations (yes/no)?",
# #         "field": "Other Loan Status",
# #         "type": "yesno"
# #     },
# #     {
# #         "id": "q16",
# #         "question": "To discuss further details with you we want to connect our area sales manager so can you please suggest a suitable date for a meeting.",
# #         "field": "Meeting Date",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q16a",
# #         "question": "What time would be convenient for you?",
# #         "field": "Meeting Time",
# #         "type": "text"
# #     },
# #     {
# #         "id": "q17",
# #         "question": "What is your CIBIL score?",
# #         "field": "CIBIL Score",
# #         "type": "numeric"
# #     },
# #     {
# #         "id": "q18",
# #         "question": "What is your current designation/job title?",
# #         "field": "Customer Designation",
# #         "type": "text"
# #     },
# #     # Co-Applicant Details (Questions-only, no extraction)
# #     {
# #         "id": "q19",
# #         "question": "What is the co-applicant's designation/job title?",
# #         "field": "Co-Applicant Designation",
# #         "type": "question_only"
# #     },
# #     {
# #         "id": "q20",
# #         "question": "What is the co-applicant's company name?",
# #         "field": "Co-Applicant Company",
# #         "type": "question_only"
# #     },
# #     {
# #         "id": "q21",
# #         "question": "What is the co-applicant's monthly salary?",
# #         "field": "Co-Applicant Salary",
# #         "type": "question_only"
# #     },
# #     {
# #         "id": "q22",
# #         "question": "What is the co-applicant's date of birth?",
# #         "field": "Co-Applicant DOB",
# #         "type": "question_only"
# #     },
# #     {
# #         "id": "q23",
# #         "question": "What is your relationship with the co-applicant?",
# #         "field": "Co-Applicant Relationship",
# #         "type": "question_only"
# #     },
# #     # Document Questions (Questions-only, no extraction)
# #     {
# #         "id": "q24",
# #         "question": "Do you have your Aadhar card, PAN card, last 3 months salary slips, last 6 months bank statement for verification, sale deed copy of the property?",
# #         "field": "Documents",
# #         "type": "question_only"
# #     }
# # ]

# # def detect_out_of_box_response(customer_response: str) -> bool:
# #     """
# #     Detect if customer is giving an objection or out-of-box response
# #     Returns True if out-of-box, False otherwise
# #     """
# #     response_lower = customer_response.lower().strip()
    
# #     # Objection patterns
# #     objection_patterns = [
# #         "don't want to share", "dont want to share",
# #         "i don't want", "i dont want",
# #         "why should i", "why would i",
# #         "what's the benefit", "whats the benefit",
# #         "what will i get", "what do i get",
# #         "not interested in sharing",
# #         "that's personal", "thats personal",
# #         "too personal", "private information",
# #         "why do you need", "why you need",
# #         "roi", "return on investment", "percentage",
# #         "better offer", "competitive",
# #         "other banks", "comparison",
# #         "not comfortable", "uncomfortable", "not comforatble",  # Include typo variations
# #         "can't share", "cant share", "cannot share",
# #         "won't share", "wont share", "will not share",
# #         "not ready to share", "hesitant to share",
# #         "reluctant to", "reluctant",
# #         "privacy concern", "concerned about privacy"
# #     ]
    
# #     # Check if any objection pattern matches
# #     for pattern in objection_patterns:
# #         if pattern in response_lower:
# #             return True
    
# #     # Additional check: detect "share" + negative words (catches typos)
# #     if "share" in response_lower:
# #         negative_words = ["not", "no", "never", "cant", "can't", "wont", "won't", "dont", "don't", "unable", "cannot"]
# #         if any(neg in response_lower for neg in negative_words):
# #             return True
    
# #     # Check for ROI/benefit questions with question marks
# #     if ("roi" in response_lower or "percent" in response_lower or "why" in response_lower) and "?" in customer_response:
# #         return True
    
# #     return False

# # def handle_out_of_box_question(customer_response: str) -> str:
# #     """
# #     Handle out-of-box questions using LLM
# #     """
# #     try:
# #         prompt = f"""The customer asked an objection or question during a loan transfer conversation: "{customer_response}"

# # Please provide a professional, empathetic response that:
# # 1. Addresses their concern
# # 2. Provides value proposition if they're asking about benefits
# # 3. Reassures them about privacy if they're concerned about sharing information
# # 4. Keeps the response concise (2-3 sentences max)
# # 5. Smoothly transitions back to the loan application process

# # Response:"""
        
# #         response = get_followup_question(prompt)
# #         return response.strip()
# #     except Exception as e:
# #         print(f" LLM error in out-of-box handling: {e}")
# #         return "I understand your concern. We ensure all your information is kept confidential and used solely for processing your loan transfer. This helps us provide you with the best possible offer. Shall we continue with the application?"

# # # def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
# # #     """
# # #     Suggest random questions from the remaining unanswered questions
# # #     Returns list of question dictionaries
# # #     """
# # #     # Define co-applicant sequence order
# # #     co_applicant_sequence = [
# # #         "Co-Applicant Company",
# # #         "Co-Applicant Designation",
# # #         "Co-Applicant Salary",
# # #         "Co-Applicant DOB",
# # #         "Co-Applicant Relationship"
# # #     ]
    
# # #     # Separate available questions into co-applicant and regular
# # #     available_regular = []
# # #     available_co_applicant = []
    
# # #     for q in QUESTION_BANK:
# # #         # Skip if already asked
# # #         if q["id"] in asked_questions:
# # #             continue
        
# # #         # Skip if field is already filled
# # #         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
# # #             continue
        
# # #         # Separate co-applicant questions
# # #         if q["field"].startswith("Co-Applicant"):
# # #             available_co_applicant.append(q)
# # #         else:
# # #             available_regular.append(q)
    
# # #     # Sort co-applicant questions by sequence
# # #     available_co_applicant.sort(key=lambda q: co_applicant_sequence.index(q["field"]) if q["field"] in co_applicant_sequence else 999)
    
# # #     # Build suggestion list
# # #     suggestions = []
    
# # #     # First, add next co-applicant question in sequence (if any available)
# # #     if available_co_applicant:
# # #         suggestions.append(available_co_applicant[0])  # Take the first one (next in sequence)
    
# # #     # Then fill remaining slots with random regular questions
# # #     remaining_slots = num_suggestions - len(suggestions)
# # #     if remaining_slots > 0 and available_regular:
# # #         if len(available_regular) <= remaining_slots:
# # #             suggestions.extend(available_regular)
# # #         else:
# # #             suggestions.extend(random.sample(available_regular, remaining_slots))
    
# # #     # If we still need more and have more co-applicant questions, add them in sequence
# # #     if len(suggestions) < num_suggestions and len(available_co_applicant) > 1:
# # #         remaining_slots = num_suggestions - len(suggestions)
# # #         suggestions.extend(available_co_applicant[1:1+remaining_slots])
    
# # #     return suggestions

# # # def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
# # #     """
# # #     Suggest random questions from the remaining unanswered questions
# # #     Returns list of question dictionaries
# # #     """
# # #     # Filter out already asked questions and questions that have been answered
# # #     available_questions = []
    
# # #     for q in QUESTION_BANK:
# # #         # Skip if already asked
# # #         if q["id"] in asked_questions:
# # #             continue
        
# # #         # Skip if field is already filled
# # #         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
# # #             continue
        
# # #         available_questions.append(q)
    
# # #     # If fewer questions available than requested, return all available
# # #     if len(available_questions) <= num_suggestions:
# # #         return available_questions
    
# # #     # Randomly select the requested number of questions
# # #     return random.sample(available_questions, num_suggestions)

# # QUESTION_GROUPS = [
# #     {
# #         "name": "Loan Details",
# #         "fields": ["Bank", "ROI", "Sanctioned Amount", "Outstanding"]
# #     },
# #     {
# #         "name": "Loan Details Other",
# #         "fields": ["EMI", "EMIs Paid", "CIBIL Score", "Tenure", "Other Loan Status"]
# #     },
# #     {
# #         "name": "Work Details",
# #         "fields": ["Company", "Customer Designation", "Salary"]
# #     },
# #     {
# #         "name": "Personal Details",
# #         "fields": ["Customer Name", "DOB"]
# #     },
# #     {
# #         "name": "Property Details",
# #         "fields": ["Property Value", "Pincode", "Property Type"]
# #     },
# #     {
# #         "name": "Co-Applicant Details",
# #         "fields": ["Co-Applicant Designation", "Co-Applicant Company", "Co-Applicant Salary", "Co-Applicant DOB", "Co-Applicant Relationship"]
# #     },
# #     {
# #         "name": "Meeting Details",
# #         "fields": ["Documents", "Meeting Date", "Meeting Time"]
# #     }
# # ]

# # def get_current_group_index(asked_questions: set, conversation_summary: dict) -> int:
# #     """
# #     Determine which group should be the primary focus based on completion status
# #     Returns the index of the first group that has unanswered questions
# #     """
# #     for idx, group in enumerate(QUESTION_GROUPS):
# #         # Check if this group has any unanswered questions
# #         for q in QUESTION_BANK:
# #             if q["field"] in group["fields"]:
# #                 # Check if not asked and not answered
# #                 if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
# #                     return idx
# #     # All groups complete, return last group
# #     return len(QUESTION_GROUPS) - 1

# # def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
# #     """
# #     Suggest random questions using grouped logic:
# #     - Focus on current group
# #     - When 1-2 questions remain in current group, start mixing in next group questions
# #     Returns list of question dictionaries
# #     """
# #     # Get the current active group
# #     current_group_idx = get_current_group_index(asked_questions, conversation_summary)
    
# #     # Collect available questions from current group
# #     current_group_questions = []
# #     for q in QUESTION_BANK:
# #         if q["field"] in QUESTION_GROUPS[current_group_idx]["fields"]:
# #             # Skip if already asked or answered
# #             if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
# #                 current_group_questions.append(q)
    
# #     # Initialize suggestions list
# #     suggestions = []
    
# #     # If current group has 3+ questions, randomly select 3 from it
# #     if len(current_group_questions) >= num_suggestions:
# #         suggestions = random.sample(current_group_questions, num_suggestions)
    
# #     # If current group has 1-2 questions, take them all and fill from next group
# #     elif len(current_group_questions) > 0:
# #         suggestions.extend(current_group_questions)
# #         remaining_slots = num_suggestions - len(current_group_questions)
        
# #         # Get questions from next group(s)
# #         next_group_idx = current_group_idx + 1
# #         while remaining_slots > 0 and next_group_idx < len(QUESTION_GROUPS):
# #             next_group_questions = []
# #             for q in QUESTION_BANK:
# #                 if q["field"] in QUESTION_GROUPS[next_group_idx]["fields"]:
# #                     if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
# #                         next_group_questions.append(q)
            
# #             # Add questions from next group
# #             if next_group_questions:
# #                 take_count = min(remaining_slots, len(next_group_questions))
# #                 suggestions.extend(random.sample(next_group_questions, take_count))
# #                 remaining_slots -= take_count
            
# #             next_group_idx += 1
    
# #     # If current group is empty, move to next group
# #     else:
# #         next_group_idx = current_group_idx + 1
# #         if next_group_idx < len(QUESTION_GROUPS):
# #             next_group_questions = []
# #             for q in QUESTION_BANK:
# #                 if q["field"] in QUESTION_GROUPS[next_group_idx]["fields"]:
# #                     if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
# #                         next_group_questions.append(q)
            
# #             if next_group_questions:
# #                 take_count = min(num_suggestions, len(next_group_questions))
# #                 suggestions = random.sample(next_group_questions, take_count)
    
# #     return suggestions

# # def detect_asked_question(agent_question: str, question_bank: list = QUESTION_BANK) -> dict:
# #     """
# #     Detect which question from the bank was asked by the agent
# #     Returns the question dictionary or None
# #     Uses improved fuzzy matching with field-specific keywords
# #     """
# #     agent_q_lower = agent_question.lower().strip()
# #     # Remove punctuation for better word matching
# #     agent_q_clean = re.sub(r'[^\w\s]', ' ', agent_q_lower)
    
# #     # Define field-specific keywords for better matching
# #     # IMPORTANT: Order matters - check more specific fields first!
# #     # Co-Applicant fields should be checked BEFORE customer fields
# #     field_keywords = {
# #         "Bank": ["bank", "bank name"],
# #         "EMI": ["monthly emi", "current emi", "emi amount", "emi"],
# #         "EMIs Paid": ["emis", "paid", "installments"],
# #         "Sanctioned Amount": ["sanctioned", "sanction", "loan amount"],
# #         "Outstanding": ["outstanding", "balance amount", "remaining"],
# #         "Tenure": ["loan tenure", "loan period"],  # Only loan-specific keywords
# #         "ROI": ["roi", "interest", "rate", "rate of interest", "interest rate"],
# #         "Pincode": ["pincode", "pin code", "pin", "postal code"],
# #         "Property Type": ["property type", "apartment", "villa", "house"],
# #         "Property Value": ["property value", "market value"],
# #         "Customer Name": ["your name", "full name"],
# #         "DOB": ["your date of birth", "your dob", "birth"],
# #         "Company": ["your company", "employer", "organization"],
# #         "Salary": ["your salary", "salary", "income"],
# #         "Other Loan Status": ["other loan", "existing loan", "ongoing loan", "obligation"],
# #         "Meeting Date": ["meeting date", "appointment date", "suitable date", "schedule a meeting"],
# #         "Meeting Time": ["meeting time", "convenient time", "schedule time"],
# #         "CIBIL Score": ["cibil", "credit score"],
# #         "Customer Designation": ["your designation", "your job", "your current designation"],
# #         # Co-Applicant fields (specific keywords for each field)
# #         "Co-Applicant Designation": ["co-applicant's designation", "co-applicant designation", "co applicant designation", "co-applicant's job"],
# #         "Co-Applicant Company": ["co-applicant's company", "co-applicant company", "co applicant company"],
# #         "Co-Applicant Salary": ["co-applicant's salary", "co-applicant salary", "co applicant salary", "co-applicant's monthly salary", "co-applicant monthly salary", "co applicant monthly salary"],
# #         "Co-Applicant DOB": ["co-applicant's dob", "co-applicant dob", "co applicant dob", "co-applicant's date of birth"],
# #         "Co-Applicant Relationship": ["relationship", "co-applicant relationship"],
# #         # Document fields (specific keywords)
# #         "Documents": ["aadhar card", "aadhaar card", "aadhar", "aadhaar", "pan card", "salary slip", "payslip", "pay slip", "bank statement", "sale deed", "deed copy", "documents", "document"]
# #     }
    
# #     # PRIORITY CHECK: If "co-applicant" or "co applicant" is in the question, ONLY match Co-Applicant fields
# #     is_co_applicant_question = "co-applicant" in agent_q_lower or "co applicant" in agent_q_lower
    
# #     # PRIORITY CHECK: If document-related keywords, check for specific document type
# #     is_document_question = any(word in agent_q_lower for word in ["provide", "document", "verification", "card", "slip", "statement", "deed"])
    
# #     # Try exact or close match
# #     for q in question_bank:
# #         q_lower = q["question"].lower()
# #         field_name = q["field"]
        
# #         # Skip non-co-applicant fields if this is a co-applicant question
# #         if is_co_applicant_question and not field_name.startswith("Co-Applicant"):
# #             continue
        
# #         # Skip co-applicant fields if this is NOT a co-applicant question
# #         if not is_co_applicant_question and field_name.startswith("Co-Applicant"):
# #             continue
        
# #         # Exact match
# #         if agent_q_lower == q_lower:
# #             return q
        
# #         # Check for field-specific keywords first
# #         if field_name in field_keywords:
# #             for keyword in field_keywords[field_name]:
# #                 if keyword in agent_q_lower:
# #                     # Found a field-specific keyword - likely a match!
# #                     # Do basic word overlap check to confirm (use cleaned version)
# #                     agent_words = set(agent_q_clean.split())
# #                     q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
# #                     q_words = set(q_clean.split())
# #                     common_words = {"is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", "do", "are", "have", "for", "can", "please", "tell", "me", "my"}
# #                     agent_words -= common_words
# #                     q_words -= common_words
                    
# #                     # If any significant words overlap, it's a match
# #                     if len(agent_words & q_words) > 0:
# #                         return q
        
# #         # Fallback: Partial match with lower threshold (40% instead of 60%)
# #         # SKIP fallback for co-applicant and document questions to prevent false matches
# #         if not is_co_applicant_question and not is_document_question:
# #             agent_words = set(agent_q_clean.split())
# #             q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
# #             q_words = set(q_clean.split())
            
# #             # Remove common words
# #             common_words = {
# #                 "is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", 
# #                 "do", "are", "have", "for", "can", "please", "tell", "me", "my",
# #                 "would", "be", "will", "when", "where", "should", "could",
# #                 "name", "date", "current", "amount", "value", "balance", "loan" 
# #             }
# #             agent_words -= common_words
# #             q_words -= common_words
            
# #             if len(q_words) > 0:
# #                 overlap = len(agent_words & q_words) / len(q_words)
# #                 if overlap >= 0.6:  
# #                     return q
    
# #     return None

# # def extract_field_from_response(question_obj: dict, customer_response: str, conversation_summary: dict) -> tuple:
# #     """
# #     Extract the field value from customer response based on the question asked
# #     Returns (success: bool, value: any)
# #     """
# #     field_name = question_obj["field"]
# #     field_type = question_obj["type"]
    
# #     response_lower = customer_response.lower().strip()
    
# #     # Check for skip/don't know
# #     skip_keywords = ["don't know", "dont know", "don't remember", "dont remember", 
# #                      "forgot", "not sure", "idk", "no idea"]
# #     if any(kw in response_lower for kw in skip_keywords):
# #         return True, "N/A"
    
# #     # Use existing detection functions
# #     detected = detect_multiple_answers(customer_response, conversation_summary, current_fields={field_name})
    
# #     if field_name in detected:
# #         return True, detected[field_name]
    
# #     # Fallback: Try to extract based on field type
# #     if field_type == "numeric":
# #         # Determine numeric type
# #         numeric_type = "money"
# #         if field_name in ["Tenure", "EMIs Paid"]:
# #             numeric_type = "plain"
# #         elif field_name == "ROI":
# #             numeric_type = "roi"
        
# #         num = extract_number_from_text(customer_response, numeric_type)
# #         if num is not None and num > 0:
# #             return True, num
    
# #     elif field_type == "text":
# #         if field_name == "Bank":
# #             bank_name = customer_response.strip().upper()
# #             if len(bank_name) > 1:
# #                 return True, bank_name
        
# #         elif field_name == "Customer Name":
# #             validated = validate_full_name(customer_response, silent=True)
# #             if validated:
# #                 return True, validated
        
# #         elif field_name == "DOB":
# #             validated = validate_dob(customer_response, silent=True)
# #             if validated:
# #                 return True, validated
        
# #         elif field_name == "Pincode":
# #             m = re.search(r"\b(\d{6})\b", customer_response)
# #             if m and validate_pincode(m.group(1)):
# #                 return True, m.group(1)
        
# #         elif field_name == "Property Type":
# #             m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", 
# #                          customer_response, re.IGNORECASE)
# #             if m:
# #                 return True, m.group(1).title()
        
# #         elif field_name == "Company":
# #             company_name = customer_response.strip().title()
# #             if len(company_name) >= 2:
# #                 return True, company_name
    
# #     elif field_type == "yesno":
# #         if re.search(r"\b(yes|yep|yeah|ya)\b", response_lower):
# #             return True, "yes"
# #         elif re.search(r"\b(no|nah|nope)\b", response_lower):
# #             return True, "no"
    
# #     elif field_type == "appointment":
# #         try:
# #             cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_response, flags=re.IGNORECASE)
# #             dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
# #             now = datetime.now()
            
# #             if 'tomorrow' in response_lower and dt.date() == now.date():
# #                 dt = dt + timedelta(days=1)
            
# #             if dt <= now + timedelta(minutes=5):
# #                 return False, None
            
# #             appt = dt.strftime("%d-%m-%Y %I:%M %p")
# #             return True, appt
# #         except:
# #             # Accept raw input if it looks like a date/time
# #             if any(word in response_lower for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm"]):
# #                 return True, customer_response.strip().title()
    
# #     return False, None

# # def chatbot_question_suggestion_flow():
# #     """
# #     New chatbot flow with question suggestions
# #     """
# #     conversation_summary = {}
# #     asked_questions = set()  # Track which questions have been asked
    
# #     print("Agent: Hello! I'm calling from ABC Housing Finance. We help customers transfer their existing home loans to get better rates and terms.")
# #     print()
    
# #     try:
# #         # Initialize all fields in conversation summary
# #         for q in QUESTION_BANK:
# #             if q["field"] not in conversation_summary:
# #                 conversation_summary[q["field"]] = {"raw": None, "parsed": None}
        
# #         while True:
# #             # Check if all questions are answered
# #             unanswered = [q for q in QUESTION_BANK 
# #                          if q["id"] not in asked_questions 
# #                          and conversation_summary[q["field"]].get("parsed") is None]
            
# #             if not unanswered:
# #                 print("\n All questions have been answered!")
# #                 break
            
# #             # Suggest 3 random questions
# #             suggestions = suggest_random_questions(asked_questions, conversation_summary, num_suggestions=3)
            
# #             if not suggestions:
# #                 break
            
# #             print("\n" + "="*60)
# #             print(" SUGGESTED QUESTIONS FOR AGENT:")
# #             for idx, q in enumerate(suggestions, 1):
# #                 print(f"   {idx}. {q['question']}")
# #             print("="*60)
# #             print()
            
# #             # Get input: Agent's question + Customer's response
# #             print("Please enter the question the agent asked followed by the customer's response:")
# #             print("Format: [Agent's Question?] [Customer's Response]")
# #             print("        OR [Agent's Question] | [Customer's Response]")
# #             print("(Or type 'exit' to quit)")
# #             print()
            
# #             user_input = input("Input: ").strip()
            
# #             if user_input.lower() in ["exit", "quit", "stop"]:
# #                 print("\nAgent: Thank you for your time. Have a great day!")
# #                 raise SystemExit()
            
# #             # Parse the input - support two formats:
# #             # 1. "Question? Answer" (preferred)
# #             # 2. "Question | Answer" (alternative)
# #             agent_question = None
# #             customer_response = None
            
# #             if "?" in user_input:
# #                 # Split on the first question mark
# #                 parts = user_input.split("?", 1)
# #                 if len(parts) == 2:
# #                     agent_question = (parts[0] + "?").strip()
# #                     customer_response = parts[1].strip()
# #             elif "|" in user_input:
# #                 # Fall back to pipe separator
# #                 parts = user_input.split("|", 1)
# #                 agent_question = parts[0].strip()
# #                 customer_response = parts[1].strip()
            
# #             if not agent_question or not customer_response:
# #                 print("⚠️ Invalid format. Please use one of:")
# #                 print("   • Question? Answer")
# #                 print("   • Question | Answer")
# #                 continue
            
# #             # Check for out-of-box response
# #             if detect_out_of_box_response(customer_response):
# #                 print("\n Detected out-of-box response/objection...")
# #                 oob_response = handle_out_of_box_question(customer_response)
# #                 print(f"\nAgent: {oob_response}")
# #                 print()
# #                 # Don't mark question as done, allow re-asking
# #                 continue
            
# #             # Detect which question was asked (search ALL questions, not just suggestions)
# #             asked_q_obj = detect_asked_question(agent_question, QUESTION_BANK)
            
# #             if not asked_q_obj:
# #                 print("⚠️ Could not identify the question asked.")
# #                 print("   Tip: Try to use keywords from the question or rephrase it.")
# #                 continue
            
# #             # Mark question as asked
# #             asked_questions.add(asked_q_obj["id"])
            
# #             # Extract answer from customer response
# #             success, value = extract_field_from_response(asked_q_obj, customer_response, conversation_summary)
            
# #             if success:
# #                 field_name = asked_q_obj["field"]
# #                 conversation_summary[field_name] = {
# #                     "raw": customer_response,
# #                     "parsed": value
# #                 }
                
# #                 # Acknowledge
# #                 if value == "N/A":
# #                     print(f"\n✓ Noted: {field_name} - Not Available")
# #                 elif isinstance(value, (int, float)):
# #                     if field_name in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
# #                         words = format_money_in_words(value)
# #                         print(f"\n✓ Understood: {field_name} as {words}")
# #                     elif field_name == "ROI":
# #                         print(f"\n✓ Understood: Interest Rate as {value}%")
# #                     else:
# #                         print(f"\n✓ Understood: {field_name} as {value}")
# #                 else:
# #                     print(f"\n✓ Understood: {field_name} as {value}")
                
# #                 # Show all extracted fields so far (one below the other)
# #                 print("\n" + "-"*60)
# #                 print("📝 EXTRACTED FIELDS SO FAR:")
# #                 print("-"*60)
# #                 for key, val_dict in conversation_summary.items():
# #                     parsed_val = val_dict.get("parsed")
# #                     if parsed_val is not None and parsed_val != "N/A":
# #                         if isinstance(parsed_val, (int, float)):
# #                             if key in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
# #                                 print(f"   • {key}: ₹{parsed_val:,.0f}")
# #                             elif key == "ROI":
# #                                 print(f"   • {key}: {parsed_val}%")
# #                             else:
# #                                 print(f"   • {key}: {parsed_val}")
# #                         else:
# #                             print(f"   • {key}: {parsed_val}")
# #                 print("-"*60)
                
# #                 # Show progress
# #                 total_questions = len(QUESTION_BANK)
# #                 answered = len(asked_questions)
# #                 print(f"\n📊 Progress: {answered}/{total_questions} questions answered")
# #             else:
# #                 print(f"\n Could not extract valid answer for {asked_q_obj['field']}. Please try again.")
# #                 # Remove from asked questions so it can be suggested again
# #                 asked_questions.discard(asked_q_obj["id"])
        
# #         # Final Summary
# #         print("\n" + "="*60)
# #         print(" CONVERSATION SUMMARY")
# #         print("="*60)
# #         for key, value in conversation_summary.items():
# #             parsed_value = value.get("parsed") if isinstance(value, dict) else value
# #             if parsed_value is not None:
# #                 print(f"{key}: {parsed_value}")
# #         print("="*60)
        
# #         print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
# #         print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
# #         print("\nAgent: Thank you for your time. Have a great day ahead!")
    
# #     except SystemExit:
# #         return

# # # ---------------------
# # # Main conversation flow
# # # ---------------------
# # def chatbot_uploaded_flow():
# #     conversation_summary = {}
# #     try:
# #         interested = {
# #             "Interested": {"type": "yesno"}
# #         }
# #         ask_multi_fields(
# #             "Hello! I'm calling from ABC Housing Finance. Are you exploring a new home loan, or are you looking to transfer your existing home loan?",
# #             interested,
# #             conversation_summary
# #         )

# #         # A) Bank + EMI + EMIs Paid
# #         bank_loan_fields = {
# #             "Bank": {"type": "text", "text_field": "bank"},
# #             "EMI": {"type": "numeric", "numeric_type": "money"},
# #             "EMIs Paid": {"type": "numeric", "numeric_type": "plain"}
# #         }
# #         ask_multi_fields(
# #             "Could you please share the Bank Name where your current loan is, your EMI Amount, and roughly how many EMIs you've already paid?",
# #             bank_loan_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # B) Sanctioned Amount + Outstanding
# #         sanctioned_fields = {
# #             "Sanctioned Amount": {"type": "numeric", "numeric_type": "money"},
# #             "Outstanding": {"type": "numeric", "numeric_type": "money"}
# #         }
# #         ask_multi_fields(
# #             "Do you remember your Sanctioned Amount and your Current Outstanding Balance?",
# #             sanctioned_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # C) Tenure + ROI
# #         tenure_fields = {
# #             "Tenure": {"type": "numeric", "numeric_type": "plain"},
# #             "ROI": {"type": "numeric", "numeric_type": "roi"}
# #         }
# #         ask_multi_fields(
# #             "What's the Loan Tenure you've opted for (in years) and your Current Rate of Interest?",
# #             tenure_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # D) Pincode + Property Type + Property Value
# #         property_fields = {
# #             "Pincode": {"type": "text", "text_field": "pincode"},
# #             "Property Type": {"type": "text"},
# #             "Property Value": {"type": "numeric", "numeric_type": "money"}
# #         }
# #         ask_multi_fields(
# #             "Can you please tell me your property's PIN code, the type of property (like an apartment, villa, or independent house), and the approximate market value?",
# #             property_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # E) Name + DOB
# #         personal_fields = {
# #             "Customer Name": {"type": "text", "text_field": "name"},
# #             "DOB": {"type": "validator", "validator": validate_dob}
# #         }
# #         ask_multi_fields(
# #             "May I have your Full Name and Date of Birth?",
# #             personal_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # F) Employer
# #         emp_fields = {
# #             "Company": {"type": "text"}
# #         }
# #         ask_multi_fields(
# #             "Could you tell me your company's name?",
# #             emp_fields,
# #             conversation_summary,
# #             optional_subfields=set() 
# #         )

# #         # G) Salary
# #         income_fields = {
# #             "Salary": {"type": "numeric", "numeric_type": "money"}
# #         }
# #         ask_multi_fields(
# #             "What is your monthly salary?",
# #             income_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # H) Other Loan Status
# #         other_status_fields = {
# #             "Other Loan Status": {"type": "yesno"}
# #         }
# #         ask_multi_fields(
# #             "Do you currently have any Other Ongoing Loans (yes/no)?",
# #             other_status_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )
        
# #         # I) Appointment
# #         appointment_fields = {"Appointment": {"type": "appointment"}}
# #         ask_multi_fields(
# #             "Finally, can you suggest a suitable Date and Time for a meeting with our Sales Manager?",
# #             appointment_fields,
# #             conversation_summary,
# #             optional_subfields=set()
# #         )

# #         # Final Summary
# #         print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
# #         print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
# #         print("\n--- Conversation Summary ---")
# #         for key, value in conversation_summary.items():
# #             parsed_value = value.get("parsed") if isinstance(value, dict) else value
# #             print(f"{key}: {parsed_value}")

# #         print("\nAgent: Thank you for your time. Have a great day ahead!")

# #     except SystemExit:
# #         return

# # if __name__ == "__main__":
# #     # Use the new question-based suggestion flow
# #     chatbot_question_suggestion_flow()
    
# #     # To use the old flow instead, uncomment the line below:
# #     # chatbot_uploaded_flow()

# import re
# import copy
# import json
# import logging
# from datetime import datetime, timedelta
# from dateutil import parser
# from llama_calling import get_followup_question
# import threading, time
# from word2number import w2n

# # --- SETUP AND CONSTANTS ---
# logging.getLogger("span_marker").setLevel(logging.ERROR)

# def keep_llama_alive():
#     while True:
#         try:
#             get_followup_question("ping")
#         except Exception as e:
#             print("⚠️ LLaMA keep-alive failed:", e)
#         time.sleep(300)

# threading.Thread(target=keep_llama_alive, daemon=True).start()

# # ---------------------
# # GEMINI EXTRACTION (Direct Import from gemini_extraction.py)
# # ---------------------

# # Import Gemini extraction
# try:
#     from gemini_extraction import run_llm as gemini_extract
#     GEMINI_EXTRACTION_AVAILABLE = True
#     print("✅ Gemini extraction module loaded successfully")
# except ImportError as e:
#     print(f"⚠️ Gemini extraction not available: {e}")
#     GEMINI_EXTRACTION_AVAILABLE = False

# # Field name mapping: Gemini camelCase → System names
# GEMINI_TO_SYSTEM_MAP = {
#     "name": "Customer Name",
#     "bankName": "Bank",
#     "rateOfInterest": "ROI",
#     "sanctionAmount": "Sanctioned Amount",
#     "EMI": "EMI",
#     "CIBILScore": "CIBIL Score",
#     "tenure": "Tenure",
#     "outstandingAmount": "Outstanding",
#     "otherObligations": "Other Loan Status",
#     "companyName": "Company",
#     "designation": "Customer Designation",
#     "salary": "Salary",
#     "dateOfBirth": "DOB",
#     "propertyMarketValue": "Property Value",
#     "propertyPincode": "Pincode",
#     "propertyLocation": "Property Location",
#     "propertyType": "Property Type",
#     "adharCard": "Aadhar Card",
#     "panCard": "PAN Card",
#     "salarySlip": "Salary Slip",
#     "bankStatement6Months": "Bank Statement",
#     "saleDeedCopy": "Sale Deed",
#     "meetingDate": "Meeting Date",
#     "meetingTime": "Meeting Time"
# }

# def llm_extract_fields(customer_input: str, missing_fields: list, conversation_summary: dict):
#     """
#     Use Gemini extraction from gemini_extraction.py
#     Converts result to match system field names
#     Returns a dictionary of field: value pairs.
#     """
#     if not missing_fields or len(customer_input.split()) < 2:
#         return {}
    
#     # Use Gemini extraction only
#     if not GEMINI_EXTRACTION_AVAILABLE:
#         print("❌ Gemini extraction not available - cannot extract fields")
#         return {}
    
#     try:
#         # Generate a unique conversation ID based on session context
#         import hashlib
#         session_data = str(conversation_summary)
#         conversation_id = hashlib.md5(session_data.encode()).hexdigest()[:8]
        
#         # Call Gemini extraction
#         print(f"🤖 Using Gemini extraction from gemini_extraction.py...")
#         result = gemini_extract(conversation_id, customer_input)
        
#         # Extract the data
#         extracted_gemini = result.get("extraction", {})
        
#         # Convert Gemini field names to system field names
#         extracted_system = {}
#         for gemini_field, value in extracted_gemini.items():
#             system_field = GEMINI_TO_SYSTEM_MAP.get(gemini_field, gemini_field)
#             # Only include if it's in the requested missing fields and not marked as "Invalid"
#             if system_field in missing_fields and value != "Invalid":
#                 extracted_system[system_field] = value
        
#         print(f"✅ Gemini extracted {len(extracted_system)} fields: {list(extracted_system.keys())}")
#         return extracted_system
        
#     except Exception as e:
#         print(f"⚠️ Gemini extraction failed: {e}")
#         import traceback
#         traceback.print_exc()
#         return {}


# def validate_llm_field(field_name: str, value, conversation_summary: dict, original_input: str = ""):
#     """
#     Validate and convert LLM-extracted field values.
#     Returns (is_valid, processed_value) tuple.
#     """
#     if value is None:
#         return False, None
    
#     try:
#         # Numeric validations
#         if field_name == "Salary":
#             val = float(value)
#             return (val > 5000), val
        
#         elif field_name == "EMI":
#             val = float(value)
#             return (val >= 500), val
        
#         elif field_name == "Sanctioned Amount":
#             val = float(value)
#             if val <= 0:
#                 return False, None
#             # Check against existing Outstanding
#             out = conversation_summary.get("Outstanding", {}).get("parsed")
#             if out and val < out:
#                 print(f"⚠️ LLM: Sanctioned amount (₹{val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}).")
#                 return False, None
#             return True, val
        
#         elif field_name == "Outstanding":
#             val = float(value)
#             if val <= 0:
#                 return False, None
#             # Check against existing Sanctioned Amount
#             sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
#             if sanc and val > sanc:
#                 print(f"⚠️ LLM: Outstanding (₹{val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}).")
#                 return False, None
#             return True, val
        
#         elif field_name == "Property Value":
#             val = float(value)
#             return (val >= 0), val
        
#         elif field_name == "ROI":
#            val = float(value)
#            return (1.0 <= val <= 25.0), val
        
#         elif field_name == "Tenure":
#             val = int(float(value))
#             return (1 <= val <= 30), val

#         # elif field_name == "Job Tenure":
#         #     try:
#         #         val = int(float(value))
#         #     except:
#         #         return False, None

#         #     # Acceptable range
#         #     is_valid_range = (1 <= val <= 30)

#         #     # Keywords that indicate job tenure (NOT total experience)
#         #     tenure_keywords = [
#         #         "job tenure", "current job", "years in current job",
#         #         "tenure", "current company", "current employer",
#         #         "same company", "job stability", "for"
#         #     ]

#         #     # Check if the user actually mentioned job tenure-like info
#         #     mentioned_in_input = any(k in original_input.lower() for k in tenure_keywords)

#         #     if is_valid_range:
#         #         if not mentioned_in_input:
#         #             print(f"⚠️ LLM Job Tenure '{val}' rejected: not mentioned in user input.")
#         #             return False, None

#         #     return is_valid_range, val

#         elif field_name == "EMIs Paid":
#             val = int(float(value))
#             return (val >= 0), val
        
#         # Text validations
#         elif field_name == "Customer Name":
#             validated = validate_full_name(str(value), silent=True)
#             return (validated is not None), validated
        
#         elif field_name == "DOB":
#             # 1. Check if DOB keywords were present in the original input
#             dob_keywords = ["dob", "date of birth", "born on", "birth date", "age"]
#             is_mentioned_in_input = any(kw in original_input.lower() for kw in dob_keywords)

#             # If the user did not mention DOB or Age, reject the LLM's guess
#             if not is_mentioned_in_input:
#                 print(f"⚠️ LLM DOB/Age rejected: keyword not explicitly mentioned in input.")
#                 return False, None
            
#             # 2. Proceed with the actual validation (which now handles age input from Step 1)
#             validated = validate_dob(str(value), silent=True)
            
#             if validated is None:
#                 # Validation failed - show detailed error (and possibly reject the LLM output)
#                 validate_dob(str(value), silent=False)
#                 return False, None
            
#             return True, validated

#         elif field_name == "Pincode":
#             # CRITICAL: Pincode must be EXACTLY in the original input
#             # Don't allow LLM to invent/complete pincodes
#             val_str = str(value).strip()
#             if not validate_pincode(val_str):
#                 return False, None
#             # Check if the exact pincode appears in the original input
#             if val_str not in original_input:
#                 print(f"⚠️ LLM pincode {val_str} not found in input. Rejecting.")
#                 return False, None
#             return True, val_str
        
#         elif field_name == "Bank":
#             val = str(value).strip().upper()
#             return (len(val) > 1 and len(val.split()) <= 3), val
        
#         elif field_name == "Company":
#             val = str(value).strip().title()
#             return (len(val) >= 2 and len(val.split()) <= 5), val
        
#         # Inside validate_llm_field (around line 431)

#         elif field_name == "Property Type":
#             val = str(value).strip().title()
#             valid_types = ["apartment", "villa", "independent house", "flat", "house", "residential", "commercial"]
#             val_lower = val.lower() 
            
#             is_valid_type = any(t in val_lower for t in valid_types)
            
#             if is_valid_type:
#                 is_mentioned_in_input = any(t in original_input.lower() for t in valid_types)
                
#                 if not is_mentioned_in_input:
#                     print(f"⚠️ LLM Property Type '{val}' rejected: not mentioned in input.")
#                     return False, None
            
#             return is_valid_type, val
        
#         elif field_name == "Other Loan Status":
#             val = str(value).lower()
#             return val in ["yes", "no"], val
        
#         elif field_name == "Meeting Date":
#             # Validate meeting date (date only, no time)
#             val_str = str(value).strip()
#             if not val_str:
#                 return False, None
            
#             # Accept common date formats
#             if any(word in val_str.lower() for word in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "tomorrow", "next", "today", "nov", "dec", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct"]):
#                 return True, val_str
            
#             # Try to validate it's a date
#             try:
#                 cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', val_str, flags=re.IGNORECASE)
#                 dt = parser.parse(cleaned, fuzzy=True, dayfirst=False)
#                 return True, val_str  # Return original format, not reformatted
#             except:
#                 return False, None
        
#         elif field_name == "Meeting Time":
#             # Validate meeting time (time only, no date)
#             val_str = str(value).strip()
#             if not val_str:
#                 return False, None
            
#             # Accept common time formats
#             if re.search(r'\d+\s*(?:am|pm|AM|PM|:)', val_str, re.IGNORECASE) or any(word in val_str.lower() for word in ["morning", "afternoon", "evening", "noon"]):
#                 return True, val_str
            
#             return False, None
        
#         # Default: accept any non-empty value
#         return True, value
        
#     except (ValueError, TypeError):
#         return False, None


# # ---------------------
# # Helper functions (existing)
# # ---------------------

# def extract_number_from_text(text: str, numeric_type="money") -> float:
#     text = text.lower().replace(",", "").strip()
#     text_cleaned = text.lower().replace("₹", "").replace("$", "").replace("usd", "").replace("inr", "").replace("gbp", "").replace("rs", "").replace("rupees", "").replace(",", "").strip()
    
#     if re.search(r'negative|minus|\-|below zero|less than zero', text_cleaned):
#         return None

#     number = None
#     unit = None

#     match = re.search(r"(\d+(\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|l|crore|cr|crs)?", text_cleaned)
#     if match:
#         try:
#             number = float(match.group(1))
#             unit = match.group(3)
#         except ValueError:
#             return None
#     else:
#         words_only = re.sub(r'[^a-z\s]', '', text.lower()) 
#         try:
#             if not words_only.strip():
#                 return None
#             number = float(w2n.word_to_num(words_only))
#             unit = None
#         except:
#             return None

#     if number is None or number < 0:
#         return None

#     if numeric_type == "money" and unit:
#         if unit in ["k", "thousand"]:
#             number *= 1_000
#         elif unit in ["lakh", "lakhs", "lac", "l"]:
#             number *= 100_000
#         elif unit in ["crore", "crores", "cr"]:
#             number *= 10_000_000

#     if numeric_type in ["plain"]: 
#         return int(number)
#     elif numeric_type in ["roi"]: 
#         return float(number)

#     return number

# def validate_pincode(pin_str):
#     try:
#         return bool(re.fullmatch(r"\d{6}", str(int(float(pin_str)))))
#     except:
#         return False

# def validate_full_name(name_str: str, silent=False):
#     name_str = name_str.strip()
#     words = name_str.split()
#     if len(words) < 2:
#         if not silent:
#             print("Agent: Please provide both first and last name.")
#         return None
#     if any(len(w.replace('.', '')) < 2 for w in words):
#         if not all(len(w) == 2 and w.endswith('.') for w in words[:-1]) and len(words[-1]) < 2:
#             if not silent:
#                 print("Agent: Please enter a valid full name (not initials only).")
#             return None
#     for word in words:
#         if not all(ch.isalpha() or ch in ["-", "'", "."] for ch in word):
#             if not silent:
#                 print("Agent: Name can only contain letters, hyphens, apostrophes, or dots.")
#             return None
#     return " ".join(w.capitalize() for w in words)

# def validate_dob(dob_str, silent=False):
#     dob_str = dob_str.lower().strip()
    
#     # Check for direct age input (e.g., "30" or "i am 30")
#     age_match = (
#         re.search(r"\b(?:i\s*am|i'm|my\s*age\s*is|age\s*is)\s*(\d{1,2})\b", dob_str, flags=re.IGNORECASE)
#         or
#         re.search(r"\b(\d{1,2})\s*(?:years?\s*old|years?|y\.o\.)\b", dob_str, flags=re.IGNORECASE)
#     )
    
#     if age_match:
#         try:
#             age = int(age_match.group(1))
#             now = datetime.now()
            
#             # Calculate approximate DOB: assume birthday has passed this year
#             dt = now.replace(year=now.year - age) 
            
#             # Validate age range (18-60)
#             if age < 18:
#                 if not silent and not getattr(validate_dob, "printed", False):
#                     print("Agent: You must be at least 18 years old.")
#                     validate_dob.printed = True
#                 return None
#             if age > 60:
#                 if not silent and not getattr(validate_dob, "printed", False):
#                     print("Agent: Age must be below 60. Therefore, you are not eligible.")
#                     validate_dob.printed = True
#                 return None
            
#             return dt.strftime("%d-%m-%Y")

#         except Exception:
#             pass # Continue to date parsing if age calculation fails

#     # --- Original Date Parsing Logic Starts Here ---
#     dob_str = re.sub(r"(?:my\s*dob\s*is|my\s*date\s*of\s*birth\s*is|i\s*was\s*born\s*on|dob\s*is|date\s*of\s*birth\s*is|it'?s|it\s*is|co[-\s_]*applicant'?s?\s*dob\s*is|my\s*co[-\s_]*applicant'?s?\s*dob\s*is|born|on|date\s*of\s*birth)\s*", "", dob_str, flags=re.IGNORECASE)
#     dob_str = re.sub(r'(\d+)(st|nd|rd|th)\b', r'\1', dob_str)
#     dob_str = re.sub(r'[^a-zA-Z0-9\s/.-]', ' ', dob_str)
#     dob_str = re.sub(r'\s+', ' ', dob_str).strip()
#     try:
#         dt = parser.parse(dob_str, dayfirst=True, fuzzy=True)
#         now = datetime.now()
#         if dt > now:
#             if dt.year > now.year and dt.year < now.year + 10:
#                 dt = dt.replace(year=dt.year - 100)
#             else:
#                 if not silent and not getattr(validate_dob, "printed", False):
#                     print("Agent: The date of birth cannot be in the future.")
#                     validate_dob.printed = True
#                 return None
#         age = (now - dt).days // 365
#         if age < 18:
#             if not silent and not getattr(validate_dob, "printed", False):
#                 print("Agent: You must be at least 18 years old.")
#                 validate_dob.printed = True
#             return None
#         if age > 60:
#             if not silent and not getattr(validate_dob, "printed", False):
#                 print("Agent: Age must be below 60. Therefore, you are not eligible.")
#                 validate_dob.printed = True
#             return None
#         return dt.strftime("%d-%m-%Y")
#     except Exception:
#         if not silent and not getattr(validate_dob, "printed", False):
#             print("Agent: Please enter a valid date of birth (e.g., 14-03-1990 or 14th March 1990).")
#             validate_dob.printed = True
            
#         return None

# def is_numeric_value(value):
#     return isinstance(value, (int, float))

# def format_field_list_natural(field_list):
#     if not field_list:
#         return ""
#     if len(field_list) == 1:
#         return f"{field_list[0]}"
#     last = field_list[-1]
#     rest = field_list[:-1]
#     return ', '.join([f"{f}" for f in rest]) + f", and {last}"

# def number_to_indian_words(num):
#     """
#     Convert a number to Indian number system words
#     (supports up to crores)
#     """
#     if num == 0:
#         return "zero"
    
#     # Handle negative numbers
#     if num < 0:
#         return "minus " + number_to_indian_words(abs(num))
    
#     # Define words for numbers
#     ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
#     teens = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", 
#              "sixteen", "seventeen", "eighteen", "nineteen"]
#     tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    
#     def convert_below_hundred(n):
#         if n == 0:
#             return ""
#         elif n < 10:
#             return ones[n]
#         elif n < 20:
#             return teens[n - 10]
#         else:
#             return tens[n // 10] + (" " + ones[n % 10] if n % 10 != 0 else "")
    
#     def convert_below_thousand(n):
#         if n == 0:
#             return ""
#         elif n < 100:
#             return convert_below_hundred(n)
#         else:
#             return ones[n // 100] + " hundred" + (" " + convert_below_hundred(n % 100) if n % 100 != 0 else "")
    
#     # Indian number system: crore, lakh, thousand, hundred
#     if num >= 10000000:  # Crores
#         crore_part = num // 10000000
#         remainder = num % 10000000
#         result = convert_below_hundred(crore_part) + " crore"
#         if remainder > 0:
#             result += " " + number_to_indian_words(remainder)
#         return result.strip()
    
#     elif num >= 100000:  # Lakhs
#         lakh_part = num // 100000
#         remainder = num % 100000
#         result = convert_below_hundred(lakh_part) + " lakh"
#         if remainder > 0:
#             result += " " + number_to_indian_words(remainder)
#         return result.strip()
    
#     elif num >= 1000:  # Thousands
#         thousand_part = num // 1000
#         remainder = num % 1000
#         result = convert_below_hundred(thousand_part) + " thousand"
#         if remainder > 0:
#             result += " " + number_to_indian_words(remainder)
#         return result.strip()
    
#     elif num >= 100:  # Hundreds
#         return convert_below_thousand(num)
    
#     else:
#         return convert_below_hundred(num)


# def format_money_in_words(amount):
#     """
#     Format money amount in Indian words with proper structure
#     """
#     if amount == 0:
#         return "zero rupees"
    
#     # Round to nearest integer for word conversion
#     amount_int = int(round(amount))
    
#     words = number_to_indian_words(amount_int)
#     return f"rupees {words}"


# def get_filled_ack_summary(fields_filled, conversation_summary):
#     """
#     Updated version with number-to-words conversion
#     """
#     ack_parts = []
    
#     for fk in fields_filled:
#         value = conversation_summary[fk]["parsed"]
        
#         if fk == "Other Loan Status":
#             part = f"Other Loan Status as {'Yes' if value == 'yes' else 'No'}"
#         elif value in ["N/A", "Unknown"]:
#             part = f"marked {fk} as unknown"
#         elif isinstance(value, (int, float)):
#             if fk in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value"]:
#                 # Convert to words
#                 words = number_to_indian_words(int(value))
#                 part = f"{fk} as {words} rupees"
#             elif fk == "ROI":
#                 original_value = value
#                 if value >= 100:
#                     value = value / 100
#                 elif value > 25:
#                     value = value / 10
#                 value = round(value, 2)
#                 part = f"Interest Rate as {value}%"
#             elif fk in ["Tenure", "EMIs Paid"]:
#                 # Convert years/numbers to words
#                 words = number_to_indian_words(int(value))
#                 if fk == "EMIs Paid":
#                     part = f"{fk} as {words}"
#                 else:
#                     part = f"{fk} as {words} years"
#             else:
#                 part = f"{fk} noted"
#         else:
#             part = f"{fk} as {value}"
        
#         ack_parts.append(part)

#     if not ack_parts:
#         return "Acknowledged."
#     if len(ack_parts) == 1:
#         return f"Understood, {ack_parts[0]}."

#     last_part = ack_parts[-1]
#     other_parts = ack_parts[:-1]
    
#     summary = "Understood " + ', '.join(other_parts) + f", and {last_part}."
#     return summary

# def implicit_ack(fields_filled, conversation_summary, missing_required):
#     ack_summary = get_filled_ack_summary(fields_filled, conversation_summary)
#     num_remaining = len(missing_required)
    
#     if num_remaining == 0:
#         final_message = ack_summary.replace('.', '')
#     else:
#         fields_str = format_field_list_natural(missing_required)
        
#         if num_remaining == 1 and missing_required[0] in ["EMI", "Sanctioned Amount", "Outstanding", "Salary"]:
#             transition_phrase = f"Now, can you provide your {missing_required[0].lower()}?"
#         elif num_remaining == 1:
#             transition_phrase = f"Moving on, what about your {missing_required[0].lower()}?"
#         else:
#             transition_phrase = f"To continue, please share your {fields_str}."

#         final_message = ack_summary.replace('.', '') + f". {transition_phrase}"

#     print(f"Agent: {final_message}")

# def llm_fallback(text: str, missing_fields_list: list = None):
#     try:
#         response = get_followup_question(f"The customer said: '{text}'. Can you provide a concise, single-sentence response/next question to keep the conversation going? Focus on the main topic.")
        
#         if missing_fields_list:
#             fields_str = format_field_list_natural(missing_fields_list)
#             response += f" Now, let's get back to your application. Could you please share your {fields_str}?"
#         return response
#     except Exception:
#         return "I'm sorry, I didn't quite catch that. Could you please rephrase or focus on the requested details?"


# # ---------------------
# # HYBRID DETECTION: Regex + LLM Fallback
# # ---------------------

# def detect_multiple_answers_regex(text: str, conversation_summary: dict, current_fields: set = None):
#     """
#     Existing regex-based detection - optimized version
#     """
#     detected = {}
#     txt = text.strip()
#     tl = txt.lower()
#     current_fields = current_fields or set()

#     # ROI detection (Enhanced with boundary checks)
#     m_roi = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|p\.a\.|per\s*annum)\b", txt, re.IGNORECASE)
#     if not m_roi:
#         # More specific pattern with word boundaries to avoid partial matches
#         m_roi = re.search(r"\b(?:roi|interest\s*rate|rate\s*of\s*interest|rate)\s*(?:is|:)?\s*(\d+(?:\.\d+)?)\b", txt, re.IGNORECASE)
#     if m_roi:
#         try:
#             val = float(m_roi.group(1))
#             if 1.0 <= val <= 25.0:
#                 detected["ROI"] = val
#         except ValueError:
#             pass

#     # EMIs Paid
#     m_emis_paid = re.search(
#         r"\b(?:i\s*have\s*|we\s*have\s*)?(?:paid|completed|done|over|finished)\s+(?P<num_val>\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)\s*(?:months?|emis?|installments?)?\b",
#         tl,
#         re.IGNORECASE
#     )
#     if m_emis_paid:
#         val = m_emis_paid.group("num_val").lower()
#         try:
#             detected["EMIs Paid"] = int(val) if val.isdigit() else w2n.word_to_num(val)
#         except Exception:
#             pass
    
#     # EMI Amount
#     m_emi = re.search(
#         r"\b(?:monthly\s+emi|emi\s+amount|installment\s+amount|emi|monthly\s*outgo)\b\s*(?:is|of|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)\b",
#         tl,
#         re.IGNORECASE
#     )
#     if m_emi:
#         val = extract_number_from_text(m_emi.group(1), "money")
#         if val is not None and val >= 500:
#             detected["EMI"] = val

#     # Sanctioned Amount (with cross-validation)
#     m_sanc = re.search(r"(?:sanctioned|loan\s*amount|original\s*loan)\s*(?:amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_sanc:
#         sanctioned_val = extract_number_from_text(m_sanc.group(1), "money")
#         if sanctioned_val is not None:
#             # Check against existing Outstanding in conversation_summary
#             out = conversation_summary.get("Outstanding", {}).get("parsed")
#             if out and sanctioned_val < out:
#                 print(f"⚠️ Warning: Sanctioned amount (₹{sanctioned_val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}). Please verify.")
#             else:
#                 detected["Sanctioned Amount"] = sanctioned_val

#     # Outstanding / Balance (with cross-validation)
#     m_out = re.search(r"(?:outstanding|balance|due|remaining)\s*(?:loan|rupees|amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_out:
#         out_val = extract_number_from_text(m_out.group(1), "money")
#         if out_val is not None:
#             # Check against existing Sanctioned Amount in conversation_summary
#             sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
#             if sanc and out_val > sanc:
#                 print(f"⚠️ Warning: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please verify.")
#             else:
#                 detected["Outstanding"] = out_val
    
#     # CRITICAL: Cross-validation when BOTH are detected in the SAME input
#     if "Sanctioned Amount" in detected and "Outstanding" in detected:
#         sanc_val = detected["Sanctioned Amount"]
#         out_val = detected["Outstanding"]
        
#         if out_val > sanc_val:
#             print(f"⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
#             print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance.")
#             # Remove both from detected - user needs to re-enter
#             del detected["Sanctioned Amount"]
#             del detected["Outstanding"]

#     # Property Value
#     m_prop = re.search(r"(?:property|market\s*value|valuation|estimated\s*value)\s*(?:value)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_prop:
#         pv = extract_number_from_text(m_prop.group(1), "money")
#         if pv is not None:
#             detected["Property Value"] = pv

#     # Pincode
#     m_pin = re.search(r"\b(\d{6})\b", txt)
#     if m_pin and validate_pincode(m_pin.group(1)):
#         is_money_context = re.search(r"rupees|lakh|crore|k|thousand|lakhs", tl)
#         if not is_money_context:
#             detected["Pincode"] = m_pin.group(1)

#     # Salary / Monthly Income
#     m_sal = re.search(r"(?:salary|monthly\s*income|take[- ]*home|earning|income\s*per\s*month)\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_sal:
#         sal = extract_number_from_text(m_sal.group(1), "money")
#         if sal is not None and sal > 5000:
#             detected["Salary"] = sal
            
#     # Bank detection
#     m_bank = re.search(r"(?:bank|loan\s*from|current\s*bank|lender|i have taken loan from the)\s*(?:name)?\s*(?:is|:)?\s*([A-Za-z&\s.]{2,40}?)(?:\s+and|\s+emi|,|\.|$)", txt, re.IGNORECASE)
#     if m_bank:
#         detected["Bank"] = m_bank.group(1).strip().upper()
#     else:
#         m_bank2 = re.search(r"\b(KOTAK|AXIS|PNB|BOB|IDBI|HDFC|ICICI|SBI|YES BANK|BAJAJ)\b", txt, re.IGNORECASE)
#         if m_bank2:
#             detected["Bank"] = m_bank2.group(0).strip().upper()

#     # Name detection
#     m_name = re.search(r"(?:my\s*name\s*is|i\s*am|this\s*is|name\s*is|name:)\s+([A-Za-z.'-]+(?:\s+[A-Za-z.'-]+)+)", txt, re.IGNORECASE)
#     if m_name:
#         validated_name = validate_full_name(m_name.group(1).strip(), silent=True)
#         if validated_name:
#             detected["Customer Name"] = validated_name

#     # DOB detection (with validation)
#     validated_dob = validate_dob(txt, silent=True)
#     if validated_dob:
#         detected["DOB"] = validated_dob
#     else:
#         # Check if DOB was attempted but failed validation
#         dob_keywords = ["dob", "date of birth", "born on", "birth date"]
#         has_date_pattern = bool(re.search(r'\d{1,2}[-/.\s]\d{1,2}[-/.\s]\d{2,4}', txt))
        
#         if any(kw in tl for kw in dob_keywords) or has_date_pattern:
#             # User tried to provide DOB but it failed validation
#             # Re-run with silent=False to show the error message
#             validate_dob(txt, silent=False)
    
#     # Appointment detection (Enhanced with time parsing)
#     m_appt = re.search(r"(?:next|this|on)?\s*(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow)\s*(?:at)?\s*(\d{1,2}(?::\d{2})?)\s*(?:am|pm)?", txt, re.IGNORECASE)
#     if not m_appt:
#         # Try date format: "13th nov", "nov 13", etc. with time
#         m_appt = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}(?::\d{2})?)\s*(am|pm)?", txt, re.IGNORECASE)
#         if m_appt:
#             day = m_appt.group(1)
#             month = m_appt.group(2).title()
#             time = m_appt.group(3)
#             am_pm = m_appt.group(4).upper() if m_appt.group(4) else "PM"
#             detected["Appointment"] = f"{day} {month} {time} {am_pm}"
#     else:
#         day = m_appt.group(1).title()
#         time = m_appt.group(2)
#         am_pm = re.search(r"pm", txt, re.IGNORECASE).group(0).upper() if re.search(r"pm", txt, re.IGNORECASE) else "AM"
#         detected["Appointment"] = f"{day} at {time} {am_pm}".replace("Am", "AM").replace("Pm", "PM")
    
#     # Tenure detection (simplified - Job Tenure and Total Experience removed)
#     if "Tenure" in current_fields or re.search(r"(?:loan\s*)?tenure|loan\s*period|loan\s*duration", txt, re.IGNORECASE):
#         m_ten_y = re.search(r"(\d+)\s*(?:years|yrs|year|y)\b", txt, re.IGNORECASE)
#         if m_ten_y:
#             tenure_val = int(m_ten_y.group(1))
#             if 1 <= tenure_val <= 30:
#                 detected["Tenure"] = tenure_val

#     # Company detection
#     m_comp = re.search(r"(?:working\s*at|work\s*at|employed\s*at|company\s*is|employer\s*name\s*is)\s+([A-Za-z0-9&\s.]{2,40}?)(?:\s+and|\s+with|\s+total|,|\.|$)", txt, re.IGNORECASE)
#     if m_comp:
#         company_name = m_comp.group(1).strip()
#         company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
#         if len(company_name.split()) <= 5 and len(company_name) >= 1:
#             detected["Company"] = company_name.title()

#     # Other loan status
#     if re.search(r"\b(yes|yep|yeah|ya|ok|okay|sure|of course|i am interested)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
#         detected["Other Loan Status"] = "yes"
#     elif re.search(r"\b(no|nah|nope|i dont have|i don't have|i do not have|none|nothing|not having)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
#         detected["Other Loan Status"] = "no"

#     return detected


# def detect_multiple_answers(text: str, conversation_summary: dict, current_fields: set = None):
#     """
#     HYBRID APPROACH: Regex first, then LLM fallback for missing fields
#     """
#     detected = {}
#     current_fields = current_fields or set()
    
#     # STAGE 1: Fast regex extraction
#     detected = detect_multiple_answers_regex(text, conversation_summary, current_fields)
    
#     # STAGE 2: LLM fallback for missing current fields
#     # Only use LLM if:
#     # - There are current fields we're looking for
#     # - We didn't find them all with regex
#     # - The input is substantial enough (not just "yes" or a number)
    
#     missing_current = current_fields - set(detected.keys())
    
#     if missing_current and len(text.split()) >= 3:  # At least 3 words for LLM
#         print("🤖 Using LLM to extract additional fields...")
#         llm_detected = llm_extract_fields(text, list(missing_current), conversation_summary)
        
#         # Validate and merge LLM results
#         for field, value in llm_detected.items():
#             if field in missing_current:
#                 is_valid, processed_value = validate_llm_field(field, value, conversation_summary, text)
#                 if is_valid:
#                     detected[field] = processed_value
#                     print(f"✓ LLM extracted: {field} = {processed_value}")
    
#     # STAGE 3: Final cross-validation for Sanctioned + Outstanding when both present
#     if "Sanctioned Amount" in detected and "Outstanding" in detected:
#         sanc_val = detected["Sanctioned Amount"]
#         out_val = detected["Outstanding"]
        
#         if out_val > sanc_val:
#             print(f"\n⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
#             print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance. They don't seem right.")
#             # Remove both - user needs to re-enter with correct values
#             del detected["Sanctioned Amount"]
#             del detected["Outstanding"]
    
#     return detected


# # ---------------------
# # ask_multi_fields (Modified to use hybrid detection)
# # ---------------------
# def ask_multi_fields(prompt: str, fields: dict, conversation_summary: dict, optional_subfields: set = None):
#     optional_subfields = optional_subfields or set()
#     required_fields = {k for k in fields.keys() if k not in optional_subfields}

#     for k in fields.keys():
#         if k not in conversation_summary:
#             conversation_summary[k] = {"raw": None, "parsed": None}

#     print(f"Agent: {prompt}")
    
#     while True:
#         all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
                    
#         customer_input = input("Customer: ").strip()
#         tl = customer_input.lower()

#         if not customer_input:
#             print("Agent: Please provide an answer.")
#             continue

#         if tl in ["exit", "stop", "quit", "no i am not interested", "i am not interested", "not interested", "bye", "no i don't have any",  "no i dont have any"]:
#             print("Agent: Thank you for your time today. We respect your decision. Have a nice day ahead.")
#             raise SystemExit()

#         all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
        
#         # 1. Check for "I Don't Know" / Skip Intent
#         skip_keywords = ["i don't know", "i dont know", "don't remember", "forgot", "not sure", "don't have", "not relevant", "idk", "no i don't have any",  "no i dont have any"]
#         if any(kw in tl for kw in skip_keywords) and all_missing_fields:
#             skipped_field = list(all_missing_fields)[0]
#             conversation_summary[skipped_field] = {"raw": customer_input, "parsed": "N/A"}
#             fields_filled_in_turn = [skipped_field]
            
#         else:
#             # 2. HYBRID DETECTION: Process with regex + LLM
#             detected = detect_multiple_answers(customer_input, conversation_summary, current_fields=all_missing_fields)
#             fields_filled_in_turn = []
#             for fk in fields.keys():
#                 if fk in detected and conversation_summary[fk].get("parsed") is None:
#                     conversation_summary[fk] = {"raw": customer_input, "parsed": detected[fk]}
#                     fields_filled_in_turn.append(fk)

#             # 3. Single-Field Parsing (Contextual Bare Answer Handling)
#             if not fields_filled_in_turn and not any(kw in tl for kw in skip_keywords):
#                 for fk in all_missing_fields:
#                     if conversation_summary[fk]["parsed"] is not None:
#                         continue

#                     meta = fields[fk]
#                     ftype = meta.get("type", "text")

#                     if ftype == "numeric":
#                         is_bare_number_input = bool(re.fullmatch(r"([0-9\.,]+\s*(?:k|thousand|lakh|lac|l|crore|cr|crs)?)\s*", customer_input, re.IGNORECASE))
#                         if is_bare_number_input or (len(customer_input.split()) < 3 and re.search(r"(\d+|one|two|...|hundred)", customer_input, re.IGNORECASE)):
                            
#                             num = extract_number_from_text(customer_input, meta.get("numeric_type", "money"))
                            
#                             # Cross-Validation Checks
#                             if fk == "Outstanding":
#                                 sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
#                                 if sanc and num and num > sanc:
#                                     print(f"Agent: Outstanding amount (₹{num:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please provide a valid outstanding amount.")
#                                     continue
#                             elif fk == "Sanctioned Amount":
#                                 out = conversation_summary.get("Outstanding", {}).get("parsed")
#                                 if out and num is not None and num < out:
#                                     print(f"Agent: Sanctioned Amount (₹{num:,.0f}) cannot be less than Outstanding amount (₹{out:,.0f}). Please provide a valid sanctioned amount.")
#                                     continue
                            
#                             if fk == "Tenure" and num is not None and (num < 1 or num > 30):
#                                 print(f"Agent: Please provide a realistic value for {fk} in years (1-30).")
#                                 continue
                            
#                             if num is not None and num > 0:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": num}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                        
#                     # Text/Validator fields
#                     elif ftype == "text" or meta.get("validator") == validate_dob:
#                         if meta.get("text_field") == "name":
#                             validated = validate_full_name(customer_input, silent=True)
#                             if validated:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": validated}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                        
#                         elif meta.get("text_field") == "pincode":
#                             m = re.search(r"\b(\d{6})\b", customer_input)
#                             if m and validate_pincode(m.group(1)):
#                                 p = m.group(1)
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": p}
#                                 fields_filled_in_turn.append(fk)
#                                 break
#                             else:
#                                 print("Agent: Please provide a valid 6-digit PIN code.")
#                                 continue
                            
#                         elif fk == "Property Type":
#                             m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", customer_input, re.IGNORECASE)
#                             if m:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": m.group(1).title()}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                            
#                         elif fk == "Bank":
#                             bank_name = customer_input.strip().upper()
#                             if len(bank_name) > 1 and len(bank_name.split()) <= 3: 
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": bank_name}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                        
#                         elif fk == "Company":
#                             company_name = customer_input.strip()
#                             company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
#                             if len(company_name.split()) <= 5 and len(company_name) >= 2:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": company_name.title()}
#                                 fields_filled_in_turn.append(fk)
#                                 break

#                         elif fk == "DOB":
#                             validated_dob = validate_dob(customer_input, silent=True)
#                             if validated_dob:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": validated_dob}
#                                 fields_filled_in_turn.append(fk)
#                                 break
#                             else:
#                                 # Show specific error message
#                                 validate_dob(customer_input, silent=False)
#                                 continue
                        
#                     # Yes/no field
#                     elif meta.get("type") == "yesno":
#                         tl_yn = customer_input.lower()
#                         if re.search(r"\b(yes|yep|yeah|ya)\b", tl_yn):
#                             conversation_summary[fk] = {"raw": customer_input, "parsed": "yes"}
#                             fields_filled_in_turn.append(fk)
#                             break
#                         elif re.search(r"\b(no|nah|nope)\b", tl_yn):
#                             conversation_summary[fk] = {"raw": customer_input, "parsed": "no"}
#                             fields_filled_in_turn.append(fk)
#                             break

#                     # Appointment field
#                     elif meta.get("type") == "appointment":
#                         try:
#                             cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_input, flags=re.IGNORECASE)
#                             dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
#                             now = datetime.now()
                            
#                             if dt.date() == now.date() and 'tomorrow' in cleaned_input.lower():
#                                 dt = dt + timedelta(days=1)
                                
#                             if dt <= now + timedelta(minutes=5):
#                                 print("Agent: Please provide a date and time that is in the future. (e.g., Tomorrow 2 PM)")
#                                 continue
                                
#                             appt = dt.strftime("%d-%m-%Y %I:%M %p")
#                             conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
#                             fields_filled_in_turn.append(fk)
#                             break
                            
#                         except Exception:
#                             if any(word in customer_input.lower() for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm", "nov", "dec", "jan"]):
#                                 appt = customer_input.strip().title()
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
#                                 fields_filled_in_turn.append(fk)
#                                 break
#                             pass

        
#         # Re-check missing required fields
#         missing_required = [k for k in required_fields if conversation_summary[k].get("parsed") is None]

#         if not missing_required:
#             if fields_filled_in_turn:
#                 implicit_ack(fields_filled_in_turn, conversation_summary, []) 
#             break

#         # Acknowledgment for fields just filled
#         if fields_filled_in_turn:
#             implicit_ack(fields_filled_in_turn, conversation_summary, missing_required)
#             continue
                
#         # If nothing was filled -> LLM Fallback or validation error
#         if not fields_filled_in_turn:
#             text = customer_input.lower().strip()
#             question_words = ["what", "why", "how", "when", "where", "who", "?"]
#             required_keywords = [fld.replace("_", " ") for fld in missing_required]
#             touches_field = any(kw in text for kw in required_keywords)
#             oob_question = any(q in text for q in question_words)

#             if touches_field:
#                 print("Agent: Please provide a valid input.")
#                 continue

#             if oob_question:
#                 llm_response = llm_fallback(customer_input, missing_fields_list=missing_required)
#                 print(f"Agent: {llm_response}")
#                 continue

#             print("Agent: Please provide a valid input.")
#             continue


# # ---------------------
# # NEW QUESTION-BASED WORKFLOW
# # ---------------------
# import random

# # Define all 20 questions with their field mappings
# QUESTION_BANK = [
#     {
#         "id": "q1",
#         "question": "Which bank is your current loan with?",
#         "field": "Bank",
#         "type": "text"
#     },
#     {
#         "id": "q2",
#         "question": "What is the monthly EMI you are currently paying?",
#         "field": "EMI",
#         "type": "numeric"
#     },
#     {
#         "id": "q3",
#         "question": "Approximately how many EMIs have you already paid?",
#         "field": "EMIs Paid",
#         "type": "numeric"
#     },
#     {
#         "id": "q4",
#         "question": "What was the Sanctioned Loan Amount?",
#         "field": "Sanctioned Amount",
#         "type": "numeric"
#     },
#     {
#         "id": "q5",
#         "question": "How much is your current Outstanding Loan Balance?",
#         "field": "Outstanding",
#         "type": "numeric"
#     },
#     {
#         "id": "q6",
#         "question": "What is the total loan tenure (in years)?",
#         "field": "Tenure",
#         "type": "numeric"
#     },
#     {
#         "id": "q7",
#         "question": "What is your current Rate of Interest?",
#         "field": "ROI",
#         "type": "numeric"
#     },
#     {
#         "id": "q8",
#         "question": "What is the PIN code of your property?",
#         "field": "Pincode",
#         "type": "text"
#     },
#     {
#         "id": "q9",
#         "question": "What type of property is it (apartment, villa, independent house, etc.)?",
#         "field": "Property Type",
#         "type": "text"
#     },
#     {
#         "id": "q10",
#         "question": "What is the approximate market value of your property?",
#         "field": "Property Value",
#         "type": "numeric"
#     },
#     {
#         "id": "q11",
#         "question": "May I know your full name?",
#         "field": "Customer Name",
#         "type": "text"
#     },
#     {
#         "id": "q12",
#         "question": "What is your Date of Birth?",
#         "field": "DOB",
#         "type": "text"
#     },
#     {
#         "id": "q13",
#         "question": "What is the name of your current company?",
#         "field": "Company",
#         "type": "text"
#     },
#     {
#         "id": "q14",
#         "question": "What is your monthly salary?",
#         "field": "Salary",
#         "type": "numeric"
#     },
#     {
#         "id": "q15",
#         "question": "Do you currently have any other ongoing loans/obligations (yes/no)?",
#         "field": "Other Loan Status",
#         "type": "yesno"
#     },
#     {
#         "id": "q16",
#         "question": "To discuss further details with you we want to connect our area sales manager so can you please suggest a suitable date for a meeting.",
#         "field": "Meeting Date",
#         "type": "text"
#     },
#     {
#         "id": "q16a",
#         "question": "What time would be convenient for you?",
#         "field": "Meeting Time",
#         "type": "text"
#     },
#     {
#         "id": "q17",
#         "question": "What is your CIBIL score?",
#         "field": "CIBIL Score",
#         "type": "numeric"
#     },
#     {
#         "id": "q18",
#         "question": "What is your current designation/job title?",
#         "field": "Customer Designation",
#         "type": "text"
#     },
#     # Co-Applicant Details (Questions-only, no extraction)
#     {
#         "id": "q19",
#         "question": "What is the co-applicant's designation/job title?",
#         "field": "Co-Applicant Designation",
#         "type": "question_only"
#     },
#     {
#         "id": "q20",
#         "question": "What is the co-applicant's company name?",
#         "field": "Co-Applicant Company",
#         "type": "question_only"
#     },
#     {
#         "id": "q21",
#         "question": "What is the co-applicant's monthly salary?",
#         "field": "Co-Applicant Salary",
#         "type": "question_only"
#     },
#     {
#         "id": "q22",
#         "question": "What is the co-applicant's date of birth?",
#         "field": "Co-Applicant DOB",
#         "type": "question_only"
#     },
#     {
#         "id": "q23",
#         "question": "What is your relationship with the co-applicant?",
#         "field": "Co-Applicant Relationship",
#         "type": "question_only"
#     },
#     # Document Questions (Questions-only, no extraction)
#     {
#         "id": "q24",
#         "question": "Do you have your Aadhar card, PAN card, last 3 months salary slips, last 6 months bank statement for verification, sale deed copy of the property?",
#         "field": "Documents",
#         "type": "question_only"
#     }
# ]

# def detect_out_of_box_response(customer_response: str) -> bool:
#     """
#     Detect if customer is giving an objection or out-of-box response
#     Returns True if out-of-box, False otherwise
#     """
#     response_lower = customer_response.lower().strip()
    
#     # Objection patterns
#     objection_patterns = [
#         "don't want to share", "dont want to share",
#         "i don't want", "i dont want",
#         "why should i", "why would i",
#         "what's the benefit", "whats the benefit",
#         "what will i get", "what do i get",
#         "not interested in sharing",
#         "that's personal", "thats personal",
#         "too personal", "private information",
#         "why do you need", "why you need",
#         "roi", "return on investment", "percentage",
#         "better offer", "competitive",
#         "other banks", "comparison",
#         "not comfortable", "uncomfortable", "not comforatble",  # Include typo variations
#         "can't share", "cant share", "cannot share",
#         "won't share", "wont share", "will not share",
#         "not ready to share", "hesitant to share",
#         "reluctant to", "reluctant",
#         "privacy concern", "concerned about privacy"
#     ]
    
#     # Check if any objection pattern matches
#     for pattern in objection_patterns:
#         if pattern in response_lower:
#             return True
    
#     # Additional check: detect "share" + negative words (catches typos)
#     if "share" in response_lower:
#         negative_words = ["not", "no", "never", "cant", "can't", "wont", "won't", "dont", "don't", "unable", "cannot"]
#         if any(neg in response_lower for neg in negative_words):
#             return True
    
#     # Check for ROI/benefit questions with question marks
#     if ("roi" in response_lower or "percent" in response_lower or "why" in response_lower) and "?" in customer_response:
#         return True
    
#     return False

# def handle_out_of_box_question(customer_response: str) -> str:
#     """
#     Handle out-of-box questions using LLM
#     """
#     try:
#         prompt = f"""The customer asked an objection or question during a loan transfer conversation: "{customer_response}"

# Please provide a professional, empathetic response that:
# 1. Addresses their concern
# 2. Provides value proposition if they're asking about benefits
# 3. Reassures them about privacy if they're concerned about sharing information
# 4. Keeps the response concise (2-3 sentences max)
# 5. Smoothly transitions back to the loan application process

# Response:"""
        
#         response = get_followup_question(prompt)
#         return response.strip()
#     except Exception as e:
#         print(f" LLM error in out-of-box handling: {e}")
#         return "I understand your concern. We ensure all your information is kept confidential and used solely for processing your loan transfer. This helps us provide you with the best possible offer. Shall we continue with the application?"

# # def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
# #     """
# #     Suggest random questions from the remaining unanswered questions
# #     Returns list of question dictionaries
# #     """
# #     # Define co-applicant sequence order
# #     co_applicant_sequence = [
# #         "Co-Applicant Company",
# #         "Co-Applicant Designation",
# #         "Co-Applicant Salary",
# #         "Co-Applicant DOB",
# #         "Co-Applicant Relationship"
# #     ]
    
# #     # Separate available questions into co-applicant and regular
# #     available_regular = []
# #     available_co_applicant = []
    
# #     for q in QUESTION_BANK:
# #         # Skip if already asked
# #         if q["id"] in asked_questions:
# #             continue
        
# #         # Skip if field is already filled
# #         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
# #             continue
        
# #         # Separate co-applicant questions
# #         if q["field"].startswith("Co-Applicant"):
# #             available_co_applicant.append(q)
# #         else:
# #             available_regular.append(q)
    
# #     # Sort co-applicant questions by sequence
# #     available_co_applicant.sort(key=lambda q: co_applicant_sequence.index(q["field"]) if q["field"] in co_applicant_sequence else 999)
    
# #     # Build suggestion list
# #     suggestions = []
    
# #     # First, add next co-applicant question in sequence (if any available)
# #     if available_co_applicant:
# #         suggestions.append(available_co_applicant[0])  # Take the first one (next in sequence)
    
# #     # Then fill remaining slots with random regular questions
# #     remaining_slots = num_suggestions - len(suggestions)
# #     if remaining_slots > 0 and available_regular:
# #         if len(available_regular) <= remaining_slots:
# #             suggestions.extend(available_regular)
# #         else:
# #             suggestions.extend(random.sample(available_regular, remaining_slots))
    
# #     # If we still need more and have more co-applicant questions, add them in sequence
# #     if len(suggestions) < num_suggestions and len(available_co_applicant) > 1:
# #         remaining_slots = num_suggestions - len(suggestions)
# #         suggestions.extend(available_co_applicant[1:1+remaining_slots])
    
# #     return suggestions

# # def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
# #     """
# #     Suggest random questions from the remaining unanswered questions
# #     Returns list of question dictionaries
# #     """
# #     # Filter out already asked questions and questions that have been answered
# #     available_questions = []
    
# #     for q in QUESTION_BANK:
# #         # Skip if already asked
# #         if q["id"] in asked_questions:
# #             continue
        
# #         # Skip if field is already filled
# #         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
# #             continue
        
# #         available_questions.append(q)
    
# #     # If fewer questions available than requested, return all available
# #     if len(available_questions) <= num_suggestions:
# #         return available_questions
    
# #     # Randomly select the requested number of questions
# #     return random.sample(available_questions, num_suggestions)

# QUESTION_GROUPS = [
#     {
#         "name": "Loan Details",
#         "fields": ["Bank", "ROI", "Sanctioned Amount", "Outstanding"]
#     },
#     {
#         "name": "Loan Details Other",
#         "fields": ["EMI", "EMIs Paid", "CIBIL Score", "Tenure", "Other Loan Status"]
#     },
#     {
#         "name": "Work Details",
#         "fields": ["Company", "Customer Designation", "Salary"]
#     },
#     {
#         "name": "Personal Details",
#         "fields": ["Customer Name", "DOB"]
#     },
#     {
#         "name": "Property Details",
#         "fields": ["Property Value", "Pincode", "Property Type"]
#     },
#     {
#         "name": "Co-Applicant Details",
#         "fields": ["Co-Applicant Designation", "Co-Applicant Company", "Co-Applicant Salary", "Co-Applicant DOB", "Co-Applicant Relationship"]
#     },
#     {
#         "name": "Meeting Details",
#         "fields": ["Documents", "Meeting Date", "Meeting Time"]
#     }
# ]

# def get_current_group_index(asked_questions: set, conversation_summary: dict) -> int:
#     """
#     Determine which group should be the primary focus based on completion status
#     Returns the index of the first group that has unanswered questions
#     """
#     for idx, group in enumerate(QUESTION_GROUPS):
#         # Check if this group has any unanswered questions
#         for q in QUESTION_BANK:
#             if q["field"] in group["fields"]:
#                 # Check if not asked and not answered
#                 if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
#                     return idx
#     # All groups complete, return last group
#     return len(QUESTION_GROUPS) - 1

# def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
#     """
#     Suggest random questions using grouped logic:
#     - Focus on current group
#     - When 1-2 questions remain in current group, start mixing in next group questions
#     Returns list of question dictionaries
#     """
#     # Get the current active group
#     current_group_idx = get_current_group_index(asked_questions, conversation_summary)
    
#     # Collect available questions from current group
#     current_group_questions = []
#     for q in QUESTION_BANK:
#         if q["field"] in QUESTION_GROUPS[current_group_idx]["fields"]:
#             # Skip if already asked or answered
#             if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
#                 current_group_questions.append(q)
    
#     # Initialize suggestions list
#     suggestions = []
    
#     # If current group has 3+ questions, randomly select 3 from it
#     if len(current_group_questions) >= num_suggestions:
#         suggestions = random.sample(current_group_questions, num_suggestions)
    
#     # If current group has 1-2 questions, take them all and fill from next group
#     elif len(current_group_questions) > 0:
#         suggestions.extend(current_group_questions)
#         remaining_slots = num_suggestions - len(current_group_questions)
        
#         # Get questions from next group(s)
#         next_group_idx = current_group_idx + 1
#         while remaining_slots > 0 and next_group_idx < len(QUESTION_GROUPS):
#             next_group_questions = []
#             for q in QUESTION_BANK:
#                 if q["field"] in QUESTION_GROUPS[next_group_idx]["fields"]:
#                     if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
#                         next_group_questions.append(q)
            
#             # Add questions from next group
#             if next_group_questions:
#                 take_count = min(remaining_slots, len(next_group_questions))
#                 suggestions.extend(random.sample(next_group_questions, take_count))
#                 remaining_slots -= take_count
            
#             next_group_idx += 1
    
#     # If current group is empty, move to next group
#     else:
#         next_group_idx = current_group_idx + 1
#         if next_group_idx < len(QUESTION_GROUPS):
#             next_group_questions = []
#             for q in QUESTION_BANK:
#                 if q["field"] in QUESTION_GROUPS[next_group_idx]["fields"]:
#                     if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
#                         next_group_questions.append(q)
            
#             if next_group_questions:
#                 take_count = min(num_suggestions, len(next_group_questions))
#                 suggestions = random.sample(next_group_questions, take_count)
    
#     return suggestions

# def detect_asked_question(agent_question: str, question_bank: list = QUESTION_BANK) -> dict:
#     """
#     Detect which question from the bank was asked by the agent
#     Returns the question dictionary or None
#     Uses improved fuzzy matching with field-specific keywords
#     """
#     agent_q_lower = agent_question.lower().strip()
#     # Remove punctuation for better word matching
#     agent_q_clean = re.sub(r'[^\w\s]', ' ', agent_q_lower)
    
#     # Define field-specific keywords for better matching
#     # IMPORTANT: Order matters - check more specific fields first!
#     # Co-Applicant fields should be checked BEFORE customer fields
#     field_keywords = {
#         "Bank": ["bank", "bank name"],
#         "EMI": ["monthly emi", "current emi", "emi amount", "emi"],
#         "EMIs Paid": ["emis", "paid", "installments"],
#         "Sanctioned Amount": ["sanctioned", "sanction", "loan amount"],
#         "Outstanding": ["outstanding", "balance amount", "remaining"],
#         "Tenure": ["loan tenure", "loan period"],  # Only loan-specific keywords
#         "ROI": ["roi", "interest", "rate", "rate of interest", "interest rate"],
#         "Pincode": ["pincode", "pin code", "pin", "postal code"],
#         "Property Type": ["property type", "apartment", "villa", "house"],
#         "Property Value": ["property value", "market value"],
#         "Customer Name": ["your name", "full name"],
#         "DOB": ["your date of birth", "your dob", "birth"],
#         "Company": ["your company", "employer", "organization"],
#         "Salary": ["your salary", "salary", "income"],
#         "Other Loan Status": ["other loan", "existing loan", "ongoing loan", "obligation"],
#         "Meeting Date": ["meeting date", "appointment date", "suitable date", "schedule a meeting"],
#         "Meeting Time": ["meeting time", "convenient time", "schedule time"],
#         "CIBIL Score": ["cibil", "credit score"],
#         "Customer Designation": ["your designation", "your job", "your current designation"],
#         # Co-Applicant fields (specific keywords for each field)
#         "Co-Applicant Designation": ["co-applicant's designation", "co-applicant designation", "co applicant designation", "co-applicant's job"],
#         "Co-Applicant Company": ["co-applicant's company", "co-applicant company", "co applicant company"],
#         "Co-Applicant Salary": ["co-applicant's salary", "co-applicant salary", "co applicant salary", "co-applicant's monthly salary", "co-applicant monthly salary", "co applicant monthly salary"],
#         "Co-Applicant DOB": ["co-applicant's dob", "co-applicant dob", "co applicant dob", "co-applicant's date of birth"],
#         "Co-Applicant Relationship": ["relationship", "co-applicant relationship"],
#         # Document fields (specific keywords)
#         "Documents": ["aadhar card", "aadhaar card", "aadhar", "aadhaar", "pan card", "salary slip", "payslip", "pay slip", "bank statement", "sale deed", "deed copy", "documents", "document"]
#     }
    
#     # PRIORITY CHECK: If "co-applicant" or "co applicant" is in the question, ONLY match Co-Applicant fields
#     is_co_applicant_question = "co-applicant" in agent_q_lower or "co applicant" in agent_q_lower
    
#     # PRIORITY CHECK: If document-related keywords, check for specific document type
#     is_document_question = any(word in agent_q_lower for word in ["provide", "document", "verification", "card", "slip", "statement", "deed"])
    
#     # Try exact or close match
#     for q in question_bank:
#         q_lower = q["question"].lower()
#         field_name = q["field"]
        
#         # Skip non-co-applicant fields if this is a co-applicant question
#         if is_co_applicant_question and not field_name.startswith("Co-Applicant"):
#             continue
        
#         # Skip co-applicant fields if this is NOT a co-applicant question
#         if not is_co_applicant_question and field_name.startswith("Co-Applicant"):
#             continue
        
#         # Exact match
#         if agent_q_lower == q_lower:
#             return q
        
#         # Check for field-specific keywords first
#         if field_name in field_keywords:
#             for keyword in field_keywords[field_name]:
#                 if keyword in agent_q_lower:
#                     # Found a field-specific keyword - likely a match!
#                     # Do basic word overlap check to confirm (use cleaned version)
#                     agent_words = set(agent_q_clean.split())
#                     q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
#                     q_words = set(q_clean.split())
#                     common_words = {"is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", "do", "are", "have", "for", "can", "please", "tell", "me", "my"}
#                     agent_words -= common_words
#                     q_words -= common_words
                    
#                     # If any significant words overlap, it's a match
#                     if len(agent_words & q_words) > 0:
#                         return q
        
#         # Fallback: Partial match with lower threshold (40% instead of 60%)
#         # SKIP fallback for co-applicant and document questions to prevent false matches
#         if not is_co_applicant_question and not is_document_question:
#             agent_words = set(agent_q_clean.split())
#             q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
#             q_words = set(q_clean.split())
            
#             # Remove common words
#             common_words = {
#                 "is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", 
#                 "do", "are", "have", "for", "can", "please", "tell", "me", "my",
#                 "would", "be", "will", "when", "where", "should", "could",
#                 "name", "date", "current", "amount", "value", "balance", "loan" 
#             }
#             agent_words -= common_words
#             q_words -= common_words
            
#             if len(q_words) > 0:
#                 overlap = len(agent_words & q_words) / len(q_words)
#                 if overlap >= 0.6:  
#                     return q
    
#     return None

# def extract_field_from_response(question_obj: dict, customer_response: str, conversation_summary: dict) -> tuple:
#     """
#     Extract the field value from customer response based on the question asked
#     Returns (success: bool, value: any)
#     """
#     field_name = question_obj["field"]
#     field_type = question_obj["type"]
    
#     response_lower = customer_response.lower().strip()
    
#     # Check for skip/don't know
#     skip_keywords = ["don't know", "dont know", "don't remember", "dont remember", 
#                      "forgot", "not sure", "idk", "no idea"]
#     if any(kw in response_lower for kw in skip_keywords):
#         return True, "N/A"
    
#     # Use existing detection functions
#     detected = detect_multiple_answers(customer_response, conversation_summary, current_fields={field_name})
    
#     if field_name in detected:
#         return True, detected[field_name]
    
#     # Fallback: Try to extract based on field type
#     if field_type == "numeric":
#         # Determine numeric type
#         numeric_type = "money"
#         if field_name in ["Tenure", "EMIs Paid"]:
#             numeric_type = "plain"
#         elif field_name == "ROI":
#             numeric_type = "roi"
        
#         num = extract_number_from_text(customer_response, numeric_type)
#         if num is not None and num > 0:
#             return True, num
    
#     elif field_type == "text":
#         if field_name == "Bank":
#             bank_name = customer_response.strip().upper()
#             if len(bank_name) > 1:
#                 return True, bank_name
        
#         elif field_name == "Customer Name":
#             validated = validate_full_name(customer_response, silent=True)
#             if validated:
#                 return True, validated
        
#         elif field_name == "DOB":
#             validated = validate_dob(customer_response, silent=True)
#             if validated:
#                 return True, validated
        
#         elif field_name == "Pincode":
#             m = re.search(r"\b(\d{6})\b", customer_response)
#             if m and validate_pincode(m.group(1)):
#                 return True, m.group(1)
        
#         elif field_name == "Property Type":
#             m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", 
#                          customer_response, re.IGNORECASE)
#             if m:
#                 return True, m.group(1).title()
        
#         elif field_name == "Company":
#             company_name = customer_response.strip().title()
#             if len(company_name) >= 2:
#                 return True, company_name
    
#     elif field_type == "yesno":
#         if re.search(r"\b(yes|yep|yeah|ya)\b", response_lower):
#             return True, "yes"
#         elif re.search(r"\b(no|nah|nope)\b", response_lower):
#             return True, "no"
    
#     elif field_type == "appointment":
#         try:
#             cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_response, flags=re.IGNORECASE)
#             dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
#             now = datetime.now()
            
#             if 'tomorrow' in response_lower and dt.date() == now.date():
#                 dt = dt + timedelta(days=1)
            
#             if dt <= now + timedelta(minutes=5):
#                 return False, None
            
#             appt = dt.strftime("%d-%m-%Y %I:%M %p")
#             return True, appt
#         except:
#             # Accept raw input if it looks like a date/time
#             if any(word in response_lower for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm"]):
#                 return True, customer_response.strip().title()
    
#     return False, None

# def chatbot_question_suggestion_flow():
#     """
#     New chatbot flow with question suggestions
#     """
#     conversation_summary = {}
#     asked_questions = set()  # Track which questions have been asked
    
#     print("Agent: Hello! I'm calling from ABC Housing Finance. We help customers transfer their existing home loans to get better rates and terms.")
#     print()
    
#     try:
#         # Initialize all fields in conversation summary
#         for q in QUESTION_BANK:
#             if q["field"] not in conversation_summary:
#                 conversation_summary[q["field"]] = {"raw": None, "parsed": None}
        
#         while True:
#             # Check if all questions are answered
#             unanswered = [q for q in QUESTION_BANK 
#                          if q["id"] not in asked_questions 
#                          and conversation_summary[q["field"]].get("parsed") is None]
            
#             if not unanswered:
#                 print("\n All questions have been answered!")
#                 break
            
#             # Suggest 3 random questions
#             suggestions = suggest_random_questions(asked_questions, conversation_summary, num_suggestions=3)
            
#             if not suggestions:
#                 break
            
#             print("\n" + "="*60)
#             print(" SUGGESTED QUESTIONS FOR AGENT:")
#             for idx, q in enumerate(suggestions, 1):
#                 print(f"   {idx}. {q['question']}")
#             print("="*60)
#             print()
            
#             # Get input: Agent's question + Customer's response
#             print("Please enter the question the agent asked followed by the customer's response:")
#             print("Format: [Agent's Question?] [Customer's Response]")
#             print("        OR [Agent's Question] | [Customer's Response]")
#             print("(Or type 'exit' to quit)")
#             print()
            
#             user_input = input("Input: ").strip()
            
#             if user_input.lower() in ["exit", "quit", "stop"]:
#                 print("\nAgent: Thank you for your time. Have a great day!")
#                 raise SystemExit()
            
#             # Parse the input - support two formats:
#             # 1. "Question? Answer" (preferred)
#             # 2. "Question | Answer" (alternative)
#             agent_question = None
#             customer_response = None
            
#             if "?" in user_input:
#                 # Split on the first question mark
#                 parts = user_input.split("?", 1)
#                 if len(parts) == 2:
#                     agent_question = (parts[0] + "?").strip()
#                     customer_response = parts[1].strip()
#             elif "|" in user_input:
#                 # Fall back to pipe separator
#                 parts = user_input.split("|", 1)
#                 agent_question = parts[0].strip()
#                 customer_response = parts[1].strip()
            
#             if not agent_question or not customer_response:
#                 print("⚠️ Invalid format. Please use one of:")
#                 print("   • Question? Answer")
#                 print("   • Question | Answer")
#                 continue
            
#             # Check for out-of-box response
#             if detect_out_of_box_response(customer_response):
#                 print("\n Detected out-of-box response/objection...")
#                 oob_response = handle_out_of_box_question(customer_response)
#                 print(f"\nAgent: {oob_response}")
#                 print()
#                 # Don't mark question as done, allow re-asking
#                 continue
            
#             # Detect which question was asked (search ALL questions, not just suggestions)
#             asked_q_obj = detect_asked_question(agent_question, QUESTION_BANK)
            
#             if not asked_q_obj:
#                 print("⚠️ Could not identify the question asked.")
#                 print("   Tip: Try to use keywords from the question or rephrase it.")
#                 continue
            
#             # Mark question as asked
#             asked_questions.add(asked_q_obj["id"])
            
#             # Extract answer from customer response
#             success, value = extract_field_from_response(asked_q_obj, customer_response, conversation_summary)
            
#             if success:
#                 field_name = asked_q_obj["field"]
#                 conversation_summary[field_name] = {
#                     "raw": customer_response,
#                     "parsed": value
#                 }
                
#                 # Acknowledge
#                 if value == "N/A":
#                     print(f"\n✓ Noted: {field_name} - Not Available")
#                 elif isinstance(value, (int, float)):
#                     if field_name in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
#                         words = format_money_in_words(value)
#                         print(f"\n✓ Understood: {field_name} as {words}")
#                     elif field_name == "ROI":
#                         print(f"\n✓ Understood: Interest Rate as {value}%")
#                     else:
#                         print(f"\n✓ Understood: {field_name} as {value}")
#                 else:
#                     print(f"\n✓ Understood: {field_name} as {value}")
                
#                 # Show all extracted fields so far (one below the other)
#                 print("\n" + "-"*60)
#                 print("📝 EXTRACTED FIELDS SO FAR:")
#                 print("-"*60)
#                 for key, val_dict in conversation_summary.items():
#                     parsed_val = val_dict.get("parsed")
#                     if parsed_val is not None and parsed_val != "N/A":
#                         if isinstance(parsed_val, (int, float)):
#                             if key in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
#                                 print(f"   • {key}: ₹{parsed_val:,.0f}")
#                             elif key == "ROI":
#                                 print(f"   • {key}: {parsed_val}%")
#                             else:
#                                 print(f"   • {key}: {parsed_val}")
#                         else:
#                             print(f"   • {key}: {parsed_val}")
#                 print("-"*60)
                
#                 # Show progress
#                 total_questions = len(QUESTION_BANK)
#                 answered = len(asked_questions)
#                 print(f"\n📊 Progress: {answered}/{total_questions} questions answered")
#             else:
#                 print(f"\n Could not extract valid answer for {asked_q_obj['field']}. Please try again.")
#                 # Remove from asked questions so it can be suggested again
#                 asked_questions.discard(asked_q_obj["id"])
        
#         # Final Summary
#         print("\n" + "="*60)
#         print(" CONVERSATION SUMMARY")
#         print("="*60)
#         for key, value in conversation_summary.items():
#             parsed_value = value.get("parsed") if isinstance(value, dict) else value
#             if parsed_value is not None:
#                 print(f"{key}: {parsed_value}")
#         print("="*60)
        
#         print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
#         print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
#         print("\nAgent: Thank you for your time. Have a great day ahead!")
    
#     except SystemExit:
#         return

# # ---------------------
# # Main conversation flow
# # ---------------------
# def chatbot_uploaded_flow():
#     conversation_summary = {}
#     try:
#         interested = {
#             "Interested": {"type": "yesno"}
#         }
#         ask_multi_fields(
#             "Hello! I'm calling from ABC Housing Finance. Are you exploring a new home loan, or are you looking to transfer your existing home loan?",
#             interested,
#             conversation_summary
#         )

#         # A) Bank + EMI + EMIs Paid
#         bank_loan_fields = {
#             "Bank": {"type": "text", "text_field": "bank"},
#             "EMI": {"type": "numeric", "numeric_type": "money"},
#             "EMIs Paid": {"type": "numeric", "numeric_type": "plain"}
#         }
#         ask_multi_fields(
#             "Could you please share the Bank Name where your current loan is, your EMI Amount, and roughly how many EMIs you've already paid?",
#             bank_loan_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # B) Sanctioned Amount + Outstanding
#         sanctioned_fields = {
#             "Sanctioned Amount": {"type": "numeric", "numeric_type": "money"},
#             "Outstanding": {"type": "numeric", "numeric_type": "money"}
#         }
#         ask_multi_fields(
#             "Do you remember your Sanctioned Amount and your Current Outstanding Balance?",
#             sanctioned_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # C) Tenure + ROI
#         tenure_fields = {
#             "Tenure": {"type": "numeric", "numeric_type": "plain"},
#             "ROI": {"type": "numeric", "numeric_type": "roi"}
#         }
#         ask_multi_fields(
#             "What's the Loan Tenure you've opted for (in years) and your Current Rate of Interest?",
#             tenure_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # D) Pincode + Property Type + Property Value
#         property_fields = {
#             "Pincode": {"type": "text", "text_field": "pincode"},
#             "Property Type": {"type": "text"},
#             "Property Value": {"type": "numeric", "numeric_type": "money"}
#         }
#         ask_multi_fields(
#             "Can you please tell me your property's PIN code, the type of property (like an apartment, villa, or independent house), and the approximate market value?",
#             property_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # E) Name + DOB
#         personal_fields = {
#             "Customer Name": {"type": "text", "text_field": "name"},
#             "DOB": {"type": "validator", "validator": validate_dob}
#         }
#         ask_multi_fields(
#             "May I have your Full Name and Date of Birth?",
#             personal_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # F) Employer
#         emp_fields = {
#             "Company": {"type": "text"}
#         }
#         ask_multi_fields(
#             "Could you tell me your company's name?",
#             emp_fields,
#             conversation_summary,
#             optional_subfields=set() 
#         )

#         # G) Salary
#         income_fields = {
#             "Salary": {"type": "numeric", "numeric_type": "money"}
#         }
#         ask_multi_fields(
#             "What is your monthly salary?",
#             income_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # H) Other Loan Status
#         other_status_fields = {
#             "Other Loan Status": {"type": "yesno"}
#         }
#         ask_multi_fields(
#             "Do you currently have any Other Ongoing Loans (yes/no)?",
#             other_status_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )
        
#         # I) Appointment
#         appointment_fields = {"Appointment": {"type": "appointment"}}
#         ask_multi_fields(
#             "Finally, can you suggest a suitable Date and Time for a meeting with our Sales Manager?",
#             appointment_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # Final Summary
#         print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
#         print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
#         print("\n--- Conversation Summary ---")
#         for key, value in conversation_summary.items():
#             parsed_value = value.get("parsed") if isinstance(value, dict) else value
#             print(f"{key}: {parsed_value}")

#         print("\nAgent: Thank you for your time. Have a great day ahead!")

#     except SystemExit:
#         return

# if __name__ == "__main__":
#     # Use the new question-based suggestion flow
#     chatbot_question_suggestion_flow()
    
#     # To use the old flow instead, uncomment the line below:
#     # chatbot_uploaded_flow()

# import re
# import copy
# import json
# import logging
# from datetime import datetime, timedelta
# from dateutil import parser
# from llama_calling import get_followup_question, get_extraction_response
# import threading, time
# from word2number import w2n

# # --- SETUP AND CONSTANTS ---
# logging.getLogger("span_marker").setLevel(logging.ERROR)

# def keep_llama_alive():
#     while True:
#         try:
#             get_followup_question("ping")
#         except Exception as e:
#             print("⚠️ LLaMA keep-alive failed:", e)
#         time.sleep(300)

# threading.Thread(target=keep_llama_alive, daemon=True).start()

# # ---------------------
# # LLM-BASED ENTITY EXTRACTION (NEW)
# # ---------------------

# def llm_extract_fields(customer_input: str, missing_fields: list, conversation_summary: dict):
#     """
#     Use LLM to extract structured data from natural language input.
#     Returns a dictionary of field: value pairs.
#     """
#     if not missing_fields or len(customer_input.split()) < 2:
#         return {}
    
#     # Build context of what we already know
#     known_data = {k: v.get('parsed') for k, v in conversation_summary.items() if v.get('parsed')}
#     known_str = json.dumps(known_data, indent=2) if known_data else "None"
    
#     # Build field descriptions with emphasis on "Job Tenure" vs "Total Experience"
#     field_descriptions = {
#         "Interested": "yes or no (text)",
#         "Bank": "bank name (text)",
#         "EMI": "monthly EMI amount in rupees (number)",
#         "EMIs Paid": "number of EMIs already paid (integer)",
#         "Sanctioned Amount": "ORIGINAL loan amount sanctioned by bank (number)",
#         "Outstanding": "REMAINING loan balance/outstanding amount (number)",
#         "Tenure": "loan tenure in years (integer)",
#         "ROI": "rate of interest as percentage - look for 'roi', 'interest', 'rate' keywords (decimal)",
#         "Pincode": "6-digit PIN code - ONLY extract if complete 6 digits appear in input (text)",
#         "Property Type": "type like apartment, villa, house (text)",
#         "Property Value": "property market value in rupees (number)",
#         "Customer Name": "full name (text)",
#         "DOB": "date of birth in DD-MM-YYYY format (text)",
#         "Company": "employer/company name (text)",
#         "Salary": "monthly salary in rupees (number)",
#         "Other Loan Status": "yes or no (text)",
#         "Meeting Date": "meeting/appointment date - extract ONLY what customer said, do NOT add year if not mentioned (text)",
#         "Meeting Time": "meeting/appointment time (text)",
#         "CIBIL Score": "credit score number between 300-900 (integer)",
#         "Customer Designation": "job title/designation (text)"
#     }
    
#     fields_context = "\n".join([f"- {field}: {field_descriptions.get(field, 'value')}" 
#                                 for field in missing_fields])
    
#     prompt = f"""
# ###Role:You are an AI that extracts structured loan and customer information from call transcripts.

# From the given call transcript text, extract ONLY clearly mentioned values for these fields:
# name, bankName, loanType, rateOfInterest, sanctionAmount, EMI, CIBILScore, tenure, outstandingAmount, otherObligations,
# companyName, designation, salary, dateOfBirth, propertyMarketValue, propertyPincode, propertyLocation,
# adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy, meetingDate, meetingTime.

# Already known:
# {known_str}

# ###Important rules:
# - If a value is NOT clearly mentioned, set that field to an empty string "".
# - Do NOT guess or infer anything.
# - Do NOT calculate or derive dateOfBirth from age. If only age is given (like "I am 35 years old") and no date is mentioned, keep dateOfBirth as "".
# - For money amounts, return only digits (no commas, words, or currency symbols). Example: "20 lakhs" → "2000000".
# - For percent, include the % symbol like "12%".
# - For document fields (adharCard, panCard, salarySlip, bankStatement6Months, saleDeedCopy):
#   - Set "Yes" or "No" ONLY if that specific document is clearly mentioned in the text (e.g., "I have Aadhaar card", "I don't have PAN card").
#   - Do NOT set these fields based only on a generic "yes" or "no" in the conversation if the document name is not mentioned near it.
# - For meetingDate, use format YYYY-MM-DD when possible.
# - For meetingTime, use 12-hour format HH:MM when possible.
# - Output ONLY a JSON object with the key "extraction" exactly in this structure.

# Customer said: "{customer_input}"

# Return ONLY the RAW JSON OBJECT, with NO PREAMBLE TEXT, NO EXPLANATIONS, and NO MARKDOWN FENCES (e.g., no ```json):"""


#     try:
#         response = get_extraction_response(prompt)
        
#         cleaned = re.sub(r'```json\s*|```|`|\s+', ' ', response).strip()
               
#         json_match = re.search(r'(\{.*\}\s*)$', cleaned, re.DOTALL)
        
#         if json_match:
#             cleaned = json_match.group(1).strip()
#         else:
#             # Fallback for simpler cases where braces might not be at start/end
#             json_match_mid = re.search(r'\{.*\}', cleaned, re.DOTALL)
#             if json_match_mid:
#                  cleaned = json_match_mid.group(0).strip()
#             else:
#                  # If no JSON braces found, treat as empty result
#                  return {}

#         extracted = json.loads(cleaned)
        
#         # Map camelCase field names back to original field names
#         CAMEL_TO_ORIGINAL = {
#             "name": "Customer Name",
#             "bankName": "Bank",
#             "loanType": "Loan Type",
#             "rateOfInterest": "ROI",
#             "sanctionAmount": "Sanctioned Amount",
#             "EMI": "EMI",
#             "CIBILScore": "CIBIL Score",
#             "tenure": "Tenure",
#             "outstandingAmount": "Outstanding",
#             "otherObligations": "Other Loan Status",
#             "companyName": "Company",
#             "designation": "Customer Designation",
#             "salary": "Salary",
#             "dateOfBirth": "DOB",
#             "propertyMarketValue": "Property Value",
#             "propertyPincode": "Pincode",
#             "propertyLocation": "Property Location",
#             "propertyType": "Property Type",
#             "adharCard": "Aadhaar Card",
#             "panCard": "PAN Card",
#             "salarySlip": "Salary Slip",
#             "bankStatement6Months": "Bank Statement",
#             "saleDeedCopy": "Sale Deed",
#             "meetingDate": "Meeting Date",
#             "meetingTime": "Meeting Time"
#         }
        
#         # Convert camelCase keys to original field names
#         converted = {}
#         if "extraction" in extracted:
#             # Handle nested "extraction" key
#             for camel_key, value in extracted["extraction"].items():
#                 original_key = CAMEL_TO_ORIGINAL.get(camel_key, camel_key)
#                 if value and value != "":  # Only include non-empty values
#                     converted[original_key] = value
#         else:
#             # Handle flat JSON structure
#             for camel_key, value in extracted.items():
#                 original_key = CAMEL_TO_ORIGINAL.get(camel_key, camel_key)
#                 if value and value != "":  # Only include non-empty values
#                     converted[original_key] = value
                
#         # Filter to only return requested fields with valid values
#         validated = {}
#         for field in missing_fields:
#             if field in converted and converted[field] is not None:
#                 validated[field] = converted[field]
        
#         return validated
        
#     except json.JSONDecodeError as e:
#         print(f"⚠️ LLM JSON parse error: {e}")
#         return {}
#     except Exception as e:
#         print(f"⚠️ LLM extraction failed: {e}")
#         return {}


# def validate_llm_field(field_name: str, value, conversation_summary: dict, original_input: str = ""):
#     """
#     Validate and convert LLM-extracted field values.
#     Returns (is_valid, processed_value) tuple.
#     """
#     if value is None:
#         return False, None
    
#     try:
#         # Numeric validations
#         if field_name == "Salary":
#             val = float(value)
#             return (val > 5000), val
        
#         elif field_name == "EMI":
#             val = float(value)
#             return (val >= 500), val
        
#         elif field_name == "Sanctioned Amount":
#             val = float(value)
#             if val <= 0:
#                 return False, None
#             # Check against existing Outstanding
#             out = conversation_summary.get("Outstanding", {}).get("parsed")
#             if out and val < out:
#                 print(f"⚠️ LLM: Sanctioned amount (₹{val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}).")
#                 return False, None
#             return True, val
        
#         elif field_name == "Outstanding":
#             val = float(value)
#             if val <= 0:
#                 return False, None
#             # Check against existing Sanctioned Amount
#             sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
#             if sanc and val > sanc:
#                 print(f"⚠️ LLM: Outstanding (₹{val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}).")
#                 return False, None
#             return True, val
        
#         elif field_name == "Property Value":
#             val = float(value)
#             return (val >= 0), val
        
#         elif field_name == "ROI":
#            val = float(value)
#            return (1.0 <= val <= 25.0), val
        
#         elif field_name == "Tenure":
#             val = int(float(value))
#             return (1 <= val <= 30), val

#         # elif field_name == "Job Tenure":
#         #     try:
#         #         val = int(float(value))
#         #     except:
#         #         return False, None

#         #     # Acceptable range
#         #     is_valid_range = (1 <= val <= 30)

#         #     # Keywords that indicate job tenure (NOT total experience)
#         #     tenure_keywords = [
#         #         "job tenure", "current job", "years in current job",
#         #         "tenure", "current company", "current employer",
#         #         "same company", "job stability", "for"
#         #     ]

#         #     # Check if the user actually mentioned job tenure-like info
#         #     mentioned_in_input = any(k in original_input.lower() for k in tenure_keywords)

#         #     if is_valid_range:
#         #         if not mentioned_in_input:
#         #             print(f"⚠️ LLM Job Tenure '{val}' rejected: not mentioned in user input.")
#         #             return False, None

#         #     return is_valid_range, val

#         elif field_name == "EMIs Paid":
#             val = int(float(value))
#             return (val >= 0), val
        
#         # Text validations
#         elif field_name == "Customer Name":
#             validated = validate_full_name(str(value), silent=True)
#             return (validated is not None), validated
        
#         elif field_name == "DOB":
#             # 1. Check if DOB keywords were present in the original input
#             dob_keywords = ["dob", "date of birth", "born on", "birth date", "age"]
#             is_mentioned_in_input = any(kw in original_input.lower() for kw in dob_keywords)

#             # If the user did not mention DOB or Age, reject the LLM's guess
#             if not is_mentioned_in_input:
#                 print(f"⚠️ LLM DOB/Age rejected: keyword not explicitly mentioned in input.")
#                 return False, None
            
#             # 2. Proceed with the actual validation (which now handles age input from Step 1)
#             validated = validate_dob(str(value), silent=True)
            
#             if validated is None:
#                 # Validation failed - show detailed error (and possibly reject the LLM output)
#                 validate_dob(str(value), silent=False)
#                 return False, None
            
#             return True, validated

#         elif field_name == "Pincode":
#             # CRITICAL: Pincode must be EXACTLY in the original input
#             # Don't allow LLM to invent/complete pincodes
#             val_str = str(value).strip()
#             if not validate_pincode(val_str):
#                 return False, None
#             # Check if the exact pincode appears in the original input
#             if val_str not in original_input:
#                 print(f"⚠️ LLM pincode {val_str} not found in input. Rejecting.")
#                 return False, None
#             return True, val_str
        
#         elif field_name == "Bank":
#             val = str(value).strip().upper()
#             return (len(val) > 1 and len(val.split()) <= 3), val
        
#         elif field_name == "Company":
#             val = str(value).strip().title()
#             return (len(val) >= 2 and len(val.split()) <= 5), val
        
#         # Inside validate_llm_field (around line 431)

#         elif field_name == "Property Type":
#             val = str(value).strip().title()
#             valid_types = ["apartment", "villa", "independent house", "flat", "house", "residential", "commercial"]
#             val_lower = val.lower() 
            
#             is_valid_type = any(t in val_lower for t in valid_types)
            
#             if is_valid_type:
#                 is_mentioned_in_input = any(t in original_input.lower() for t in valid_types)
                
#                 if not is_mentioned_in_input:
#                     print(f"⚠️ LLM Property Type '{val}' rejected: not mentioned in input.")
#                     return False, None
            
#             return is_valid_type, val
        
#         elif field_name == "Other Loan Status":
#             val = str(value).lower()
#             return val in ["yes", "no"], val
        
#         elif field_name == "Meeting Date":
#             # Validate meeting date (date only, no time)
#             val_str = str(value).strip()
#             if not val_str:
#                 return False, None
            
#             # Accept common date formats
#             if any(word in val_str.lower() for word in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "tomorrow", "next", "today", "nov", "dec", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct"]):
#                 return True, val_str
            
#             # Try to validate it's a date
#             try:
#                 cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', val_str, flags=re.IGNORECASE)
#                 dt = parser.parse(cleaned, fuzzy=True, dayfirst=False)
#                 return True, val_str  # Return original format, not reformatted
#             except:
#                 return False, None
        
#         elif field_name == "Meeting Time":
#             # Validate meeting time (time only, no date)
#             val_str = str(value).strip()
#             if not val_str:
#                 return False, None
            
#             # Accept common time formats
#             if re.search(r'\d+\s*(?:am|pm|AM|PM|:)', val_str, re.IGNORECASE) or any(word in val_str.lower() for word in ["morning", "afternoon", "evening", "noon"]):
#                 return True, val_str
            
#             return False, None
        
#         # Default: accept any non-empty value
#         return True, value
        
#     except (ValueError, TypeError):
#         return False, None


# # ---------------------
# # Helper functions (existing)
# # ---------------------

# def extract_number_from_text(text: str, numeric_type="money") -> float:
#     text = text.lower().replace(",", "").strip()
#     text_cleaned = text.lower().replace("₹", "").replace("$", "").replace("usd", "").replace("inr", "").replace("gbp", "").replace("rs", "").replace("rupees", "").replace(",", "").strip()
    
#     if re.search(r'negative|minus|\-|below zero|less than zero', text_cleaned):
#         return None

#     number = None
#     unit = None

#     match = re.search(r"(\d+(\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|l|crore|cr|crs)?", text_cleaned)
#     if match:
#         try:
#             number = float(match.group(1))
#             unit = match.group(3)
#         except ValueError:
#             return None
#     else:
#         words_only = re.sub(r'[^a-z\s]', '', text.lower()) 
#         try:
#             if not words_only.strip():
#                 return None
#             number = float(w2n.word_to_num(words_only))
#             unit = None
#         except:
#             return None

#     if number is None or number < 0:
#         return None

#     if numeric_type == "money" and unit:
#         if unit in ["k", "thousand"]:
#             number *= 1_000
#         elif unit in ["lakh", "lakhs", "lac", "l"]:
#             number *= 100_000
#         elif unit in ["crore", "crores", "cr"]:
#             number *= 10_000_000

#     if numeric_type in ["plain"]: 
#         return int(number)
#     elif numeric_type in ["roi"]: 
#         return float(number)

#     return number

# def validate_pincode(pin_str):
#     try:
#         return bool(re.fullmatch(r"\d{6}", str(int(float(pin_str)))))
#     except:
#         return False

# def validate_full_name(name_str: str, silent=False):
#     name_str = name_str.strip()
#     words = name_str.split()
#     if len(words) < 2:
#         if not silent:
#             print("Agent: Please provide both first and last name.")
#         return None
#     if any(len(w.replace('.', '')) < 2 for w in words):
#         if not all(len(w) == 2 and w.endswith('.') for w in words[:-1]) and len(words[-1]) < 2:
#             if not silent:
#                 print("Agent: Please enter a valid full name (not initials only).")
#             return None
#     for word in words:
#         if not all(ch.isalpha() or ch in ["-", "'", "."] for ch in word):
#             if not silent:
#                 print("Agent: Name can only contain letters, hyphens, apostrophes, or dots.")
#             return None
#     return " ".join(w.capitalize() for w in words)

# def validate_dob(dob_str, silent=False):
#     dob_str = dob_str.lower().strip()
    
#     # Check for direct age input (e.g., "30" or "i am 30")
#     age_match = (
#         re.search(r"\b(?:i\s*am|i'm|my\s*age\s*is|age\s*is)\s*(\d{1,2})\b", dob_str, flags=re.IGNORECASE)
#         or
#         re.search(r"\b(\d{1,2})\s*(?:years?\s*old|years?|y\.o\.)\b", dob_str, flags=re.IGNORECASE)
#     )
    
#     if age_match:
#         try:
#             age = int(age_match.group(1))
#             now = datetime.now()
            
#             # Calculate approximate DOB: assume birthday has passed this year
#             dt = now.replace(year=now.year - age) 
            
#             # Validate age range (18-60)
#             if age < 18:
#                 if not silent and not getattr(validate_dob, "printed", False):
#                     print("Agent: You must be at least 18 years old.")
#                     validate_dob.printed = True
#                 return None
#             if age > 60:
#                 if not silent and not getattr(validate_dob, "printed", False):
#                     print("Agent: Age must be below 60. Therefore, you are not eligible.")
#                     validate_dob.printed = True
#                 return None
            
#             return dt.strftime("%d-%m-%Y")

#         except Exception:
#             pass # Continue to date parsing if age calculation fails

#     # --- Original Date Parsing Logic Starts Here ---
#     dob_str = re.sub(r"(?:my\s*dob\s*is|my\s*date\s*of\s*birth\s*is|i\s*was\s*born\s*on|dob\s*is|date\s*of\s*birth\s*is|it'?s|it\s*is|co[-\s_]*applicant'?s?\s*dob\s*is|my\s*co[-\s_]*applicant'?s?\s*dob\s*is|born|on|date\s*of\s*birth)\s*", "", dob_str, flags=re.IGNORECASE)
#     dob_str = re.sub(r'(\d+)(st|nd|rd|th)\b', r'\1', dob_str)
#     dob_str = re.sub(r'[^a-zA-Z0-9\s/.-]', ' ', dob_str)
#     dob_str = re.sub(r'\s+', ' ', dob_str).strip()
#     try:
#         dt = parser.parse(dob_str, dayfirst=True, fuzzy=True)
#         now = datetime.now()
#         if dt > now:
#             if dt.year > now.year and dt.year < now.year + 10:
#                 dt = dt.replace(year=dt.year - 100)
#             else:
#                 if not silent and not getattr(validate_dob, "printed", False):
#                     print("Agent: The date of birth cannot be in the future.")
#                     validate_dob.printed = True
#                 return None
#         age = (now - dt).days // 365
#         if age < 18:
#             if not silent and not getattr(validate_dob, "printed", False):
#                 print("Agent: You must be at least 18 years old.")
#                 validate_dob.printed = True
#             return None
#         if age > 60:
#             if not silent and not getattr(validate_dob, "printed", False):
#                 print("Agent: Age must be below 60. Therefore, you are not eligible.")
#                 validate_dob.printed = True
#             return None
#         return dt.strftime("%d-%m-%Y")
#     except Exception:
#         if not silent and not getattr(validate_dob, "printed", False):
#             print("Agent: Please enter a valid date of birth (e.g., 14-03-1990 or 14th March 1990).")
#             validate_dob.printed = True
            
#         return None

# def is_numeric_value(value):
#     return isinstance(value, (int, float))

# def format_field_list_natural(field_list):
#     if not field_list:
#         return ""
#     if len(field_list) == 1:
#         return f"{field_list[0]}"
#     last = field_list[-1]
#     rest = field_list[:-1]
#     return ', '.join([f"{f}" for f in rest]) + f", and {last}"

# def number_to_indian_words(num):
#     """
#     Convert a number to Indian number system words
#     (supports up to crores)
#     """
#     if num == 0:
#         return "zero"
    
#     # Handle negative numbers
#     if num < 0:
#         return "minus " + number_to_indian_words(abs(num))
    
#     # Define words for numbers
#     ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
#     teens = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", 
#              "sixteen", "seventeen", "eighteen", "nineteen"]
#     tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    
#     def convert_below_hundred(n):
#         if n == 0:
#             return ""
#         elif n < 10:
#             return ones[n]
#         elif n < 20:
#             return teens[n - 10]
#         else:
#             return tens[n // 10] + (" " + ones[n % 10] if n % 10 != 0 else "")
    
#     def convert_below_thousand(n):
#         if n == 0:
#             return ""
#         elif n < 100:
#             return convert_below_hundred(n)
#         else:
#             return ones[n // 100] + " hundred" + (" " + convert_below_hundred(n % 100) if n % 100 != 0 else "")
    
#     # Indian number system: crore, lakh, thousand, hundred
#     if num >= 10000000:  # Crores
#         crore_part = num // 10000000
#         remainder = num % 10000000
#         result = convert_below_hundred(crore_part) + " crore"
#         if remainder > 0:
#             result += " " + number_to_indian_words(remainder)
#         return result.strip()
    
#     elif num >= 100000:  # Lakhs
#         lakh_part = num // 100000
#         remainder = num % 100000
#         result = convert_below_hundred(lakh_part) + " lakh"
#         if remainder > 0:
#             result += " " + number_to_indian_words(remainder)
#         return result.strip()
    
#     elif num >= 1000:  # Thousands
#         thousand_part = num // 1000
#         remainder = num % 1000
#         result = convert_below_hundred(thousand_part) + " thousand"
#         if remainder > 0:
#             result += " " + number_to_indian_words(remainder)
#         return result.strip()
    
#     elif num >= 100:  # Hundreds
#         return convert_below_thousand(num)
    
#     else:
#         return convert_below_hundred(num)


# def format_money_in_words(amount):
#     """
#     Format money amount in Indian words with proper structure
#     """
#     if amount == 0:
#         return "zero rupees"
    
#     # Round to nearest integer for word conversion
#     amount_int = int(round(amount))
    
#     words = number_to_indian_words(amount_int)
#     return f"rupees {words}"


# def get_filled_ack_summary(fields_filled, conversation_summary):
#     """
#     Updated version with number-to-words conversion
#     """
#     ack_parts = []
    
#     for fk in fields_filled:
#         value = conversation_summary[fk]["parsed"]
        
#         if fk == "Other Loan Status":
#             part = f"Other Loan Status as {'Yes' if value == 'yes' else 'No'}"
#         elif value in ["N/A", "Unknown"]:
#             part = f"marked {fk} as unknown"
#         elif isinstance(value, (int, float)):
#             if fk in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value"]:
#                 # Convert to words
#                 words = number_to_indian_words(int(value))
#                 part = f"{fk} as {words} rupees"
#             elif fk == "ROI":
#                 original_value = value
#                 if value >= 100:
#                     value = value / 100
#                 elif value > 25:
#                     value = value / 10
#                 value = round(value, 2)
#                 part = f"Interest Rate as {value}%"
#             elif fk in ["Tenure", "EMIs Paid"]:
#                 # Convert years/numbers to words
#                 words = number_to_indian_words(int(value))
#                 if fk == "EMIs Paid":
#                     part = f"{fk} as {words}"
#                 else:
#                     part = f"{fk} as {words} years"
#             else:
#                 part = f"{fk} noted"
#         else:
#             part = f"{fk} as {value}"
        
#         ack_parts.append(part)

#     if not ack_parts:
#         return "Acknowledged."
#     if len(ack_parts) == 1:
#         return f"Understood, {ack_parts[0]}."

#     last_part = ack_parts[-1]
#     other_parts = ack_parts[:-1]
    
#     summary = "Understood " + ', '.join(other_parts) + f", and {last_part}."
#     return summary

# def implicit_ack(fields_filled, conversation_summary, missing_required):
#     ack_summary = get_filled_ack_summary(fields_filled, conversation_summary)
#     num_remaining = len(missing_required)
    
#     if num_remaining == 0:
#         final_message = ack_summary.replace('.', '')
#     else:
#         fields_str = format_field_list_natural(missing_required)
        
#         if num_remaining == 1 and missing_required[0] in ["EMI", "Sanctioned Amount", "Outstanding", "Salary"]:
#             transition_phrase = f"Now, can you provide your {missing_required[0].lower()}?"
#         elif num_remaining == 1:
#             transition_phrase = f"Moving on, what about your {missing_required[0].lower()}?"
#         else:
#             transition_phrase = f"To continue, please share your {fields_str}."

#         final_message = ack_summary.replace('.', '') + f". {transition_phrase}"

#     print(f"Agent: {final_message}")

# def llm_fallback(text: str, missing_fields_list: list = None):
#     try:
#         response = get_followup_question(f"The customer said: '{text}'. Can you provide a concise, single-sentence response/next question to keep the conversation going? Focus on the main topic.")
        
#         if missing_fields_list:
#             fields_str = format_field_list_natural(missing_fields_list)
#             response += f" Now, let's get back to your application. Could you please share your {fields_str}?"
#         return response
#     except Exception:
#         return "I'm sorry, I didn't quite catch that. Could you please rephrase or focus on the requested details?"


# # ---------------------
# # HYBRID DETECTION: Regex + LLM Fallback
# # ---------------------

# def detect_multiple_answers_regex(text: str, conversation_summary: dict, current_fields: set = None):
#     """
#     Existing regex-based detection - optimized version
#     """
#     detected = {}
#     txt = text.strip()
#     tl = txt.lower()
#     current_fields = current_fields or set()

#     # ROI detection (Enhanced with boundary checks)
#     m_roi = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|p\.a\.|per\s*annum)\b", txt, re.IGNORECASE)
#     if not m_roi:
#         # More specific pattern with word boundaries to avoid partial matches
#         m_roi = re.search(r"\b(?:roi|interest\s*rate|rate\s*of\s*interest|rate)\s*(?:is|:)?\s*(\d+(?:\.\d+)?)\b", txt, re.IGNORECASE)
#     if m_roi:
#         try:
#             val = float(m_roi.group(1))
#             if 1.0 <= val <= 25.0:
#                 detected["ROI"] = val
#         except ValueError:
#             pass

#     # EMIs Paid
#     m_emis_paid = re.search(
#         r"\b(?:i\s*have\s*|we\s*have\s*)?(?:paid|completed|done|over|finished)\s+(?P<num_val>\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)\s*(?:months?|emis?|installments?)?\b",
#         tl,
#         re.IGNORECASE
#     )
#     if m_emis_paid:
#         val = m_emis_paid.group("num_val").lower()
#         try:
#             detected["EMIs Paid"] = int(val) if val.isdigit() else w2n.word_to_num(val)
#         except Exception:
#             pass
    
#     # EMI Amount
#     m_emi = re.search(
#         r"\b(?:monthly\s+emi|emi\s+amount|installment\s+amount|emi|monthly\s*outgo)\b\s*(?:is|of|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)\b",
#         tl,
#         re.IGNORECASE
#     )
#     if m_emi:
#         val = extract_number_from_text(m_emi.group(1), "money")
#         if val is not None and val >= 500:
#             detected["EMI"] = val

#     # Sanctioned Amount (with cross-validation)
#     m_sanc = re.search(r"(?:sanctioned|loan\s*amount|original\s*loan)\s*(?:amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_sanc:
#         sanctioned_val = extract_number_from_text(m_sanc.group(1), "money")
#         if sanctioned_val is not None:
#             # Check against existing Outstanding in conversation_summary
#             out = conversation_summary.get("Outstanding", {}).get("parsed")
#             if out and sanctioned_val < out:
#                 print(f"⚠️ Warning: Sanctioned amount (₹{sanctioned_val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}). Please verify.")
#             else:
#                 detected["Sanctioned Amount"] = sanctioned_val

#     # Outstanding / Balance (with cross-validation)
#     m_out = re.search(r"(?:outstanding|balance|due|remaining)\s*(?:loan|rupees|amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_out:
#         out_val = extract_number_from_text(m_out.group(1), "money")
#         if out_val is not None:
#             # Check against existing Sanctioned Amount in conversation_summary
#             sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
#             if sanc and out_val > sanc:
#                 print(f"⚠️ Warning: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please verify.")
#             else:
#                 detected["Outstanding"] = out_val
    
#     # CRITICAL: Cross-validation when BOTH are detected in the SAME input
#     if "Sanctioned Amount" in detected and "Outstanding" in detected:
#         sanc_val = detected["Sanctioned Amount"]
#         out_val = detected["Outstanding"]
        
#         if out_val > sanc_val:
#             print(f"⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
#             print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance.")
#             # Remove both from detected - user needs to re-enter
#             del detected["Sanctioned Amount"]
#             del detected["Outstanding"]

#     # Property Value
#     m_prop = re.search(r"(?:property|market\s*value|valuation|estimated\s*value)\s*(?:value)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_prop:
#         pv = extract_number_from_text(m_prop.group(1), "money")
#         if pv is not None:
#             detected["Property Value"] = pv

#     # Pincode
#     m_pin = re.search(r"\b(\d{6})\b", txt)
#     if m_pin and validate_pincode(m_pin.group(1)):
#         is_money_context = re.search(r"rupees|lakh|crore|k|thousand|lakhs", tl)
#         if not is_money_context:
#             detected["Pincode"] = m_pin.group(1)

#     # Salary / Monthly Income
#     m_sal = re.search(r"(?:salary|monthly\s*income|take[- ]*home|earning|income\s*per\s*month)\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
#     if m_sal:
#         sal = extract_number_from_text(m_sal.group(1), "money")
#         if sal is not None and sal > 5000:
#             detected["Salary"] = sal
            
#     # Bank detection
#     m_bank = re.search(r"(?:bank|loan\s*from|current\s*bank|lender|i have taken loan from the)\s*(?:name)?\s*(?:is|:)?\s*([A-Za-z&\s.]{2,40}?)(?:\s+and|\s+emi|,|\.|$)", txt, re.IGNORECASE)
#     if m_bank:
#         detected["Bank"] = m_bank.group(1).strip().upper()
#     else:
#         m_bank2 = re.search(r"\b(KOTAK|AXIS|PNB|BOB|IDBI|HDFC|ICICI|SBI|YES BANK|BAJAJ)\b", txt, re.IGNORECASE)
#         if m_bank2:
#             detected["Bank"] = m_bank2.group(0).strip().upper()

#     # Name detection
#     m_name = re.search(r"(?:my\s*name\s*is|i\s*am|this\s*is|name\s*is|name:)\s+([A-Za-z.'-]+(?:\s+[A-Za-z.'-]+)+)", txt, re.IGNORECASE)
#     if m_name:
#         validated_name = validate_full_name(m_name.group(1).strip(), silent=True)
#         if validated_name:
#             detected["Customer Name"] = validated_name

#     # DOB detection (with validation)
#     validated_dob = validate_dob(txt, silent=True)
#     if validated_dob:
#         detected["DOB"] = validated_dob
#     else:
#         # Check if DOB was attempted but failed validation
#         dob_keywords = ["dob", "date of birth", "born on", "birth date"]
#         has_date_pattern = bool(re.search(r'\d{1,2}[-/.\s]\d{1,2}[-/.\s]\d{2,4}', txt))
        
#         if any(kw in tl for kw in dob_keywords) or has_date_pattern:
#             # User tried to provide DOB but it failed validation
#             # Re-run with silent=False to show the error message
#             validate_dob(txt, silent=False)
    
#     # Appointment detection (Enhanced with time parsing)
#     m_appt = re.search(r"(?:next|this|on)?\s*(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow)\s*(?:at)?\s*(\d{1,2}(?::\d{2})?)\s*(?:am|pm)?", txt, re.IGNORECASE)
#     if not m_appt:
#         # Try date format: "13th nov", "nov 13", etc. with time
#         m_appt = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}(?::\d{2})?)\s*(am|pm)?", txt, re.IGNORECASE)
#         if m_appt:
#             day = m_appt.group(1)
#             month = m_appt.group(2).title()
#             time = m_appt.group(3)
#             am_pm = m_appt.group(4).upper() if m_appt.group(4) else "PM"
#             detected["Appointment"] = f"{day} {month} {time} {am_pm}"
#     else:
#         day = m_appt.group(1).title()
#         time = m_appt.group(2)
#         am_pm = re.search(r"pm", txt, re.IGNORECASE).group(0).upper() if re.search(r"pm", txt, re.IGNORECASE) else "AM"
#         detected["Appointment"] = f"{day} at {time} {am_pm}".replace("Am", "AM").replace("Pm", "PM")
    
#     # Tenure detection (simplified - Job Tenure and Total Experience removed)
#     if "Tenure" in current_fields or re.search(r"(?:loan\s*)?tenure|loan\s*period|loan\s*duration", txt, re.IGNORECASE):
#         m_ten_y = re.search(r"(\d+)\s*(?:years|yrs|year|y)\b", txt, re.IGNORECASE)
#         if m_ten_y:
#             tenure_val = int(m_ten_y.group(1))
#             if 1 <= tenure_val <= 30:
#                 detected["Tenure"] = tenure_val

#     # Company detection
#     m_comp = re.search(r"(?:working\s*at|work\s*at|employed\s*at|company\s*is|employer\s*name\s*is)\s+([A-Za-z0-9&\s.]{2,40}?)(?:\s+and|\s+with|\s+total|,|\.|$)", txt, re.IGNORECASE)
#     if m_comp:
#         company_name = m_comp.group(1).strip()
#         company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
#         if len(company_name.split()) <= 5 and len(company_name) >= 1:
#             detected["Company"] = company_name.title()

#     # Other loan status
#     if re.search(r"\b(yes|yep|yeah|ya|ok|okay|sure|of course|i am interested)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
#         detected["Other Loan Status"] = "yes"
#     elif re.search(r"\b(no|nah|nope|i dont have|i don't have|i do not have|none|nothing|not having)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
#         detected["Other Loan Status"] = "no"

#     return detected


# def detect_multiple_answers(text: str, conversation_summary: dict, current_fields: set = None):
#     """
#     HYBRID APPROACH: Regex first, then LLM fallback for missing fields
#     """
#     detected = {}
#     current_fields = current_fields or set()
    
#     # STAGE 1: Fast regex extraction
#     detected = detect_multiple_answers_regex(text, conversation_summary, current_fields)
    
#     # STAGE 2: LLM fallback for missing current fields
#     # Only use LLM if:
#     # - There are current fields we're looking for
#     # - We didn't find them all with regex
#     # - The input is substantial enough (not just "yes" or a number)
    
#     missing_current = current_fields - set(detected.keys())
    
#     if missing_current and len(text.split()) >= 3:  # At least 3 words for LLM
#         print("🤖 Using LLM to extract additional fields...")
#         llm_detected = llm_extract_fields(text, list(missing_current), conversation_summary)
        
#         # Validate and merge LLM results
#         for field, value in llm_detected.items():
#             if field in missing_current:
#                 is_valid, processed_value = validate_llm_field(field, value, conversation_summary, text)
#                 if is_valid:
#                     detected[field] = processed_value
#                     print(f"✓ LLM extracted: {field} = {processed_value}")
    
#     # STAGE 3: Final cross-validation for Sanctioned + Outstanding when both present
#     if "Sanctioned Amount" in detected and "Outstanding" in detected:
#         sanc_val = detected["Sanctioned Amount"]
#         out_val = detected["Outstanding"]
        
#         if out_val > sanc_val:
#             print(f"\n⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
#             print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance. They don't seem right.")
#             # Remove both - user needs to re-enter with correct values
#             del detected["Sanctioned Amount"]
#             del detected["Outstanding"]
    
#     return detected


# # ---------------------
# # ask_multi_fields (Modified to use hybrid detection)
# # ---------------------
# def ask_multi_fields(prompt: str, fields: dict, conversation_summary: dict, optional_subfields: set = None):
#     optional_subfields = optional_subfields or set()
#     required_fields = {k for k in fields.keys() if k not in optional_subfields}

#     for k in fields.keys():
#         if k not in conversation_summary:
#             conversation_summary[k] = {"raw": None, "parsed": None}

#     print(f"Agent: {prompt}")
    
#     while True:
#         all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
                    
#         customer_input = input("Customer: ").strip()
#         tl = customer_input.lower()

#         if not customer_input:
#             print("Agent: Please provide an answer.")
#             continue

#         if tl in ["exit", "stop", "quit", "no i am not interested", "i am not interested", "not interested", "bye", "no i don't have any",  "no i dont have any"]:
#             print("Agent: Thank you for your time today. We respect your decision. Have a nice day ahead.")
#             raise SystemExit()

#         all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
        
#         # 1. Check for "I Don't Know" / Skip Intent
#         skip_keywords = ["i don't know", "i dont know", "don't remember", "forgot", "not sure", "don't have", "not relevant", "idk", "no i don't have any",  "no i dont have any"]
#         if any(kw in tl for kw in skip_keywords) and all_missing_fields:
#             skipped_field = list(all_missing_fields)[0]
#             conversation_summary[skipped_field] = {"raw": customer_input, "parsed": "N/A"}
#             fields_filled_in_turn = [skipped_field]
            
#         else:
#             # 2. HYBRID DETECTION: Process with regex + LLM
#             detected = detect_multiple_answers(customer_input, conversation_summary, current_fields=all_missing_fields)
#             fields_filled_in_turn = []
#             for fk in fields.keys():
#                 if fk in detected and conversation_summary[fk].get("parsed") is None:
#                     conversation_summary[fk] = {"raw": customer_input, "parsed": detected[fk]}
#                     fields_filled_in_turn.append(fk)

#             # 3. Single-Field Parsing (Contextual Bare Answer Handling)
#             if not fields_filled_in_turn and not any(kw in tl for kw in skip_keywords):
#                 for fk in all_missing_fields:
#                     if conversation_summary[fk]["parsed"] is not None:
#                         continue

#                     meta = fields[fk]
#                     ftype = meta.get("type", "text")

#                     if ftype == "numeric":
#                         is_bare_number_input = bool(re.fullmatch(r"([0-9\.,]+\s*(?:k|thousand|lakh|lac|l|crore|cr|crs)?)\s*", customer_input, re.IGNORECASE))
#                         if is_bare_number_input or (len(customer_input.split()) < 3 and re.search(r"(\d+|one|two|...|hundred)", customer_input, re.IGNORECASE)):
                            
#                             num = extract_number_from_text(customer_input, meta.get("numeric_type", "money"))
                            
#                             # Cross-Validation Checks
#                             if fk == "Outstanding":
#                                 sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
#                                 if sanc and num and num > sanc:
#                                     print(f"Agent: Outstanding amount (₹{num:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please provide a valid outstanding amount.")
#                                     continue
#                             elif fk == "Sanctioned Amount":
#                                 out = conversation_summary.get("Outstanding", {}).get("parsed")
#                                 if out and num is not None and num < out:
#                                     print(f"Agent: Sanctioned Amount (₹{num:,.0f}) cannot be less than Outstanding amount (₹{out:,.0f}). Please provide a valid sanctioned amount.")
#                                     continue
                            
#                             if fk == "Tenure" and num is not None and (num < 1 or num > 30):
#                                 print(f"Agent: Please provide a realistic value for {fk} in years (1-30).")
#                                 continue
                            
#                             if num is not None and num > 0:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": num}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                        
#                     # Text/Validator fields
#                     elif ftype == "text" or meta.get("validator") == validate_dob:
#                         if meta.get("text_field") == "name":
#                             validated = validate_full_name(customer_input, silent=True)
#                             if validated:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": validated}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                        
#                         elif meta.get("text_field") == "pincode":
#                             m = re.search(r"\b(\d{6})\b", customer_input)
#                             if m and validate_pincode(m.group(1)):
#                                 p = m.group(1)
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": p}
#                                 fields_filled_in_turn.append(fk)
#                                 break
#                             else:
#                                 print("Agent: Please provide a valid 6-digit PIN code.")
#                                 continue
                            
#                         elif fk == "Property Type":
#                             m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", customer_input, re.IGNORECASE)
#                             if m:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": m.group(1).title()}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                            
#                         elif fk == "Bank":
#                             bank_name = customer_input.strip().upper()
#                             if len(bank_name) > 1 and len(bank_name.split()) <= 3: 
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": bank_name}
#                                 fields_filled_in_turn.append(fk)
#                                 break
                        
#                         elif fk == "Company":
#                             company_name = customer_input.strip()
#                             company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
#                             if len(company_name.split()) <= 5 and len(company_name) >= 2:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": company_name.title()}
#                                 fields_filled_in_turn.append(fk)
#                                 break

#                         elif fk == "DOB":
#                             validated_dob = validate_dob(customer_input, silent=True)
#                             if validated_dob:
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": validated_dob}
#                                 fields_filled_in_turn.append(fk)
#                                 break
#                             else:
#                                 # Show specific error message
#                                 validate_dob(customer_input, silent=False)
#                                 continue
                        
#                     # Yes/no field
#                     elif meta.get("type") == "yesno":
#                         tl_yn = customer_input.lower()
#                         if re.search(r"\b(yes|yep|yeah|ya)\b", tl_yn):
#                             conversation_summary[fk] = {"raw": customer_input, "parsed": "yes"}
#                             fields_filled_in_turn.append(fk)
#                             break
#                         elif re.search(r"\b(no|nah|nope)\b", tl_yn):
#                             conversation_summary[fk] = {"raw": customer_input, "parsed": "no"}
#                             fields_filled_in_turn.append(fk)
#                             break

#                     # Appointment field
#                     elif meta.get("type") == "appointment":
#                         try:
#                             cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_input, flags=re.IGNORECASE)
#                             dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
#                             now = datetime.now()
                            
#                             if dt.date() == now.date() and 'tomorrow' in cleaned_input.lower():
#                                 dt = dt + timedelta(days=1)
                                
#                             if dt <= now + timedelta(minutes=5):
#                                 print("Agent: Please provide a date and time that is in the future. (e.g., Tomorrow 2 PM)")
#                                 continue
                                
#                             appt = dt.strftime("%d-%m-%Y %I:%M %p")
#                             conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
#                             fields_filled_in_turn.append(fk)
#                             break
                            
#                         except Exception:
#                             if any(word in customer_input.lower() for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm", "nov", "dec", "jan"]):
#                                 appt = customer_input.strip().title()
#                                 conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
#                                 fields_filled_in_turn.append(fk)
#                                 break
#                             pass

        
#         # Re-check missing required fields
#         missing_required = [k for k in required_fields if conversation_summary[k].get("parsed") is None]

#         if not missing_required:
#             if fields_filled_in_turn:
#                 implicit_ack(fields_filled_in_turn, conversation_summary, []) 
#             break

#         # Acknowledgment for fields just filled
#         if fields_filled_in_turn:
#             implicit_ack(fields_filled_in_turn, conversation_summary, missing_required)
#             continue
                
#         # If nothing was filled -> LLM Fallback or validation error
#         if not fields_filled_in_turn:
#             text = customer_input.lower().strip()
#             question_words = ["what", "why", "how", "when", "where", "who", "?"]
#             required_keywords = [fld.replace("_", " ") for fld in missing_required]
#             touches_field = any(kw in text for kw in required_keywords)
#             oob_question = any(q in text for q in question_words)

#             if touches_field:
#                 print("Agent: Please provide a valid input.")
#                 continue

#             if oob_question:
#                 llm_response = llm_fallback(customer_input, missing_fields_list=missing_required)
#                 print(f"Agent: {llm_response}")
#                 continue

#             print("Agent: Please provide a valid input.")
#             continue


# # ---------------------
# # NEW QUESTION-BASED WORKFLOW
# # ---------------------
# import random

# # Define all 20 questions with their field mappings
# QUESTION_BANK = [
#     {
#         "id": "q1",
#         "question": "Which bank is your current loan with?",
#         "field": "Bank",
#         "type": "text"
#     },
#     {
#         "id": "q2",
#         "question": "What is the monthly EMI you are currently paying?",
#         "field": "EMI",
#         "type": "numeric"
#     },
#     {
#         "id": "q3",
#         "question": "Approximately how many EMIs have you already paid?",
#         "field": "EMIs Paid",
#         "type": "numeric"
#     },
#     {
#         "id": "q4",
#         "question": "What was the Sanctioned Loan Amount?",
#         "field": "Sanctioned Amount",
#         "type": "numeric"
#     },
#     {
#         "id": "q5",
#         "question": "How much is your current Outstanding Loan Balance?",
#         "field": "Outstanding",
#         "type": "numeric"
#     },
#     {
#         "id": "q6",
#         "question": "What is the total loan tenure you opted for (in years)?",
#         "field": "Tenure",
#         "type": "numeric"
#     },
#     {
#         "id": "q7",
#         "question": "What is your current Rate of Interest?",
#         "field": "ROI",
#         "type": "numeric"
#     },
#     {
#         "id": "q8",
#         "question": "What is the PIN code of your property?",
#         "field": "Pincode",
#         "type": "text"
#     },
#     {
#         "id": "q9",
#         "question": "What type of property is it (apartment, villa, independent house, etc.)?",
#         "field": "Property Type",
#         "type": "text"
#     },
#     {
#         "id": "q10",
#         "question": "What is the approximate market value of your property?",
#         "field": "Property Value",
#         "type": "numeric"
#     },
#     {
#         "id": "q11",
#         "question": "May I know your full name?",
#         "field": "Customer Name",
#         "type": "text"
#     },
#     {
#         "id": "q12",
#         "question": "What is your Date of Birth?",
#         "field": "DOB",
#         "type": "text"
#     },
#     {
#         "id": "q13",
#         "question": "What is the name of your current company?",
#         "field": "Company",
#         "type": "text"
#     },
#     {
#         "id": "q14",
#         "question": "What is your monthly salary?",
#         "field": "Salary",
#         "type": "numeric"
#     },
#     {
#         "id": "q15",
#         "question": "Do you currently have any other ongoing loans (yes/no)?",
#         "field": "Other Loan Status",
#         "type": "yesno"
#     },
#     {
#         "id": "q16",
#         "question": "Please suggest a suitable date for a meeting with our Sales Manager.",
#         "field": "Meeting Date",
#         "type": "text"
#     },
#     {
#         "id": "q16a",
#         "question": "What time would be convenient for you?",
#         "field": "Meeting Time",
#         "type": "text"
#     },
#     {
#         "id": "q17",
#         "question": "What is your CIBIL score?",
#         "field": "CIBIL Score",
#         "type": "numeric"
#     },
#     {
#         "id": "q18",
#         "question": "What is your current designation/job title?",
#         "field": "Customer Designation",
#         "type": "text"
#     },
#     # Co-Applicant Details (Questions-only, no extraction)
#     {
#         "id": "q19",
#         "question": "What is the co-applicant's designation/job title?",
#         "field": "Co-Applicant Designation",
#         "type": "question_only"
#     },
#     {
#         "id": "q20",
#         "question": "What is the co-applicant's company name?",
#         "field": "Co-Applicant Company",
#         "type": "question_only"
#     },
#     {
#         "id": "q21",
#         "question": "What is the co-applicant's monthly salary?",
#         "field": "Co-Applicant Salary",
#         "type": "question_only"
#     },
#     {
#         "id": "q22",
#         "question": "What is the co-applicant's date of birth?",
#         "field": "Co-Applicant DOB",
#         "type": "question_only"
#     },
#     {
#         "id": "q23",
#         "question": "What is your relationship with the co-applicant?",
#         "field": "Co-Applicant Relationship",
#         "type": "question_only"
#     },
#     # Document Questions (Questions-only, no extraction)
#     {
#         "id": "q24",
#         "question": "Can you provide your Aadhar card for verification?",
#         "field": "Aadhar Card",
#         "type": "question_only"
#     },
#     {
#         "id": "q25",
#         "question": "Can you provide your PAN card for verification?",
#         "field": "PAN Card",
#         "type": "question_only"
#     },
#     {
#         "id": "q26",
#         "question": "Can you provide your last 3 months salary slips?",
#         "field": "Salary Slip",
#         "type": "question_only"
#     },
#     {
#         "id": "q27",
#         "question": "Can you provide your last 6 months bank statement?",
#         "field": "Bank Statement",
#         "type": "question_only"
#     },
#     {
#         "id": "q28",
#         "question": "Can you provide the sale deed copy of the property?",
#         "field": "Sale Deed Copy",
#         "type": "question_only"
#     }
# ]

# def detect_out_of_box_response(customer_response: str) -> bool:
#     """
#     Detect if customer is giving an objection or out-of-box response
#     Returns True if out-of-box, False otherwise
#     """
#     response_lower = customer_response.lower().strip()
    
#     # Objection patterns
#     objection_patterns = [
#         "don't want to share", "dont want to share",
#         "i don't want", "i dont want",
#         "why should i", "why would i",
#         "what's the benefit", "whats the benefit",
#         "what will i get", "what do i get",
#         "not interested in sharing",
#         "that's personal", "thats personal",
#         "too personal", "private information",
#         "why do you need", "why you need",
#         "roi", "return on investment", "percentage",
#         "better offer", "competitive",
#         "other banks", "comparison",
#         "not comfortable", "uncomfortable", "not comforatble",  # Include typo variations
#         "can't share", "cant share", "cannot share",
#         "won't share", "wont share", "will not share",
#         "not ready to share", "hesitant to share",
#         "reluctant to", "reluctant",
#         "privacy concern", "concerned about privacy"
#     ]
    
#     # Check if any objection pattern matches
#     for pattern in objection_patterns:
#         if pattern in response_lower:
#             return True
    
#     # Additional check: detect "share" + negative words (catches typos)
#     if "share" in response_lower:
#         negative_words = ["not", "no", "never", "cant", "can't", "wont", "won't", "dont", "don't", "unable", "cannot"]
#         if any(neg in response_lower for neg in negative_words):
#             return True
    
#     # Check for ROI/benefit questions with question marks
#     if ("roi" in response_lower or "percent" in response_lower or "why" in response_lower) and "?" in customer_response:
#         return True
    
#     return False

# def handle_out_of_box_question(customer_response: str) -> str:
#     """
#     Handle out-of-box questions using LLM
#     """
#     try:
#         prompt = f"""The customer asked an objection or question during a loan transfer conversation: "{customer_response}"

# Please provide a professional, empathetic response that:
# 1. Addresses their concern
# 2. Provides value proposition if they're asking about benefits
# 3. Reassures them about privacy if they're concerned about sharing information
# 4. Keeps the response concise (2-3 sentences max)
# 5. Smoothly transitions back to the loan application process

# Response:"""
        
#         response = get_followup_question(prompt)
#         return response.strip()
#     except Exception as e:
#         print(f" LLM error in out-of-box handling: {e}")
#         return "I understand your concern. We ensure all your information is kept confidential and used solely for processing your loan transfer. This helps us provide you with the best possible offer. Shall we continue with the application?"

# def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
#     """
#     Suggest random questions from the remaining unanswered questions
#     Co-applicant questions are suggested in sequence order
#     Returns list of question dictionaries
#     """
#     # Define co-applicant sequence order
#     co_applicant_sequence = [
#         "Co-Applicant Company",
#         "Co-Applicant Designation",
#         "Co-Applicant Salary",
#         "Co-Applicant DOB",
#         "Co-Applicant Relationship"
#     ]
    
#     # Separate available questions into co-applicant and regular
#     available_regular = []
#     available_co_applicant = []
    
#     for q in QUESTION_BANK:
#         # Skip if already asked
#         if q["id"] in asked_questions:
#             continue
        
#         # Skip if field is already filled
#         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
#             continue
        
#         # Separate co-applicant questions
#         if q["field"].startswith("Co-Applicant"):
#             available_co_applicant.append(q)
#         else:
#             available_regular.append(q)
    
#     # Sort co-applicant questions by sequence
#     available_co_applicant.sort(key=lambda q: co_applicant_sequence.index(q["field"]) if q["field"] in co_applicant_sequence else 999)
    
#     # Build suggestion list
#     suggestions = []
    
#     # First, add next co-applicant question in sequence (if any available)
#     if available_co_applicant:
#         suggestions.append(available_co_applicant[0])  # Take the first one (next in sequence)
    
#     # Then fill remaining slots with random regular questions
#     remaining_slots = num_suggestions - len(suggestions)
#     if remaining_slots > 0 and available_regular:
#         if len(available_regular) <= remaining_slots:
#             suggestions.extend(available_regular)
#         else:
#             suggestions.extend(random.sample(available_regular, remaining_slots))
    
#     # If we still need more and have more co-applicant questions, add them in sequence
#     if len(suggestions) < num_suggestions and len(available_co_applicant) > 1:
#         remaining_slots = num_suggestions - len(suggestions)
#         suggestions.extend(available_co_applicant[1:1+remaining_slots])
    
#     return suggestions

# def detect_asked_question(agent_question: str, question_bank: list = QUESTION_BANK) -> dict:
#     """
#     Detect which question from the bank was asked by the agent
#     Returns the question dictionary or None
#     Uses improved fuzzy matching with field-specific keywords
#     """
#     agent_q_lower = agent_question.lower().strip()
#     # Remove punctuation for better word matching
#     agent_q_clean = re.sub(r'[^\w\s]', ' ', agent_q_lower)
    
#     # Define field-specific keywords for better matching
#     # IMPORTANT: Order matters - check more specific fields first!
#     # Co-Applicant fields should be checked BEFORE customer fields
#     field_keywords = {
#         "Bank": ["bank"],
#         "EMI": ["monthly emi", "current emi", "emi amount", "emi"],
#         "EMIs Paid": ["emis", "paid", "installments"],
#         "Sanctioned Amount": ["sanctioned", "sanction", "loan amount"],
#         "Outstanding": ["outstanding", "balance", "remaining"],
#         "Tenure": ["loan tenure", "loan period"],  # Only loan-specific keywords
#         "ROI": ["roi", "interest", "rate"],
#         "Pincode": ["pincode", "pin code", "pin", "postal code"],
#         "Property Type": ["property type", "apartment", "villa", "house"],
#         "Property Value": ["property value", "market value"],
#         "Customer Name": ["your name", "full name"],
#         "DOB": ["your date of birth", "your dob", "birth"],
#         "Company": ["your company", "employer", "organization"],
#         "Salary": ["your salary", "monthly salary", "income"],
#         "Other Loan Status": ["other loan", "existing loan", "ongoing loan"],
#         "Meeting Date": ["meeting", "appointment", "date", "suitable date"],
#         "Meeting Time": ["time", "convenient", "meeting time"],
#         "CIBIL Score": ["cibil", "credit score"],
#         "Customer Designation": ["your designation", "your job", "your current designation"],
#         # Co-Applicant fields (specific keywords for each field)
#         "Co-Applicant Designation": ["co-applicant's designation", "co-applicant designation", "co applicant designation", "co-applicant's job"],
#         "Co-Applicant Company": ["co-applicant's company", "co-applicant company", "co applicant company"],
#         "Co-Applicant Salary": ["co-applicant's salary", "co-applicant salary", "co applicant salary"],
#         "Co-Applicant DOB": ["co-applicant's dob", "co-applicant dob", "co applicant dob", "co-applicant's date of birth"],
#         "Co-Applicant Relationship": ["relationship", "co-applicant relationship"],
#         # Document fields (specific keywords)
#         "Aadhar Card": ["aadhar card", "aadhaar card", "aadhar", "aadhaar"],
#         "PAN Card": ["pan card"],
#         "Salary Slip": ["salary slip", "payslip", "pay slip"],
#         "Bank Statement": ["bank statement"],
#         "Sale Deed Copy": ["sale deed", "deed copy"]
#     }
    
#     # PRIORITY CHECK: If "co-applicant" or "co applicant" is in the question, ONLY match Co-Applicant fields
#     is_co_applicant_question = "co-applicant" in agent_q_lower or "co applicant" in agent_q_lower
    
#     # PRIORITY CHECK: If document-related keywords, check for specific document type
#     is_document_question = any(word in agent_q_lower for word in ["provide", "document", "verification", "card", "slip", "statement", "deed"])
    
#     # Try exact or close match
#     for q in question_bank:
#         q_lower = q["question"].lower()
#         field_name = q["field"]
        
#         # Skip non-co-applicant fields if this is a co-applicant question
#         if is_co_applicant_question and not field_name.startswith("Co-Applicant"):
#             continue
        
#         # Skip co-applicant fields if this is NOT a co-applicant question
#         if not is_co_applicant_question and field_name.startswith("Co-Applicant"):
#             continue
        
#         # Exact match
#         if agent_q_lower == q_lower:
#             return q
        
#         # Check for field-specific keywords first
#         if field_name in field_keywords:
#             for keyword in field_keywords[field_name]:
#                 if keyword in agent_q_lower:
#                     # Found a field-specific keyword - likely a match!
#                     # Do basic word overlap check to confirm (use cleaned version)
#                     agent_words = set(agent_q_clean.split())
#                     q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
#                     q_words = set(q_clean.split())
#                     common_words = {"is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", "do", "are", "have", "for", "can", "please", "tell", "me", "my"}
#                     agent_words -= common_words
#                     q_words -= common_words
                    
#                     # If any significant words overlap, it's a match
#                     if len(agent_words & q_words) > 0:
#                         return q
        
#         # Fallback: Partial match with lower threshold (40% instead of 60%)
#         # SKIP fallback for co-applicant and document questions to prevent false matches
#         if not is_co_applicant_question and not is_document_question:
#             agent_words = set(agent_q_clean.split())
#             q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
#             q_words = set(q_clean.split())
            
#             # Remove common words
#             common_words = {"is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", "do", "are", "have", "for", "can", "please", "tell", "me", "my"}
#             agent_words -= common_words
#             q_words -= common_words
            
#             if len(q_words) > 0:
#                 overlap = len(agent_words & q_words) / len(q_words)
#                 if overlap >= 0.4:  # Lowered from 0.6 to 0.4
#                     return q
    
#     return None

# def extract_field_from_response(question_obj: dict, customer_response: str, conversation_summary: dict) -> tuple:
#     """
#     Extract the field value from customer response based on the question asked
#     Returns (success: bool, value: any)
#     """
#     field_name = question_obj["field"]
#     field_type = question_obj["type"]
    
#     response_lower = customer_response.lower().strip()
    
#     # Check for skip/don't know
#     skip_keywords = ["don't know", "dont know", "don't remember", "dont remember", 
#                      "forgot", "not sure", "idk", "no idea"]
#     if any(kw in response_lower for kw in skip_keywords):
#         return True, "N/A"
    
#     # Use existing detection functions
#     detected = detect_multiple_answers(customer_response, conversation_summary, current_fields={field_name})
    
#     if field_name in detected:
#         return True, detected[field_name]
    
#     # Fallback: Try to extract based on field type
#     if field_type == "numeric":
#         # Determine numeric type
#         numeric_type = "money"
#         if field_name in ["Tenure", "EMIs Paid"]:
#             numeric_type = "plain"
#         elif field_name == "ROI":
#             numeric_type = "roi"
        
#         num = extract_number_from_text(customer_response, numeric_type)
#         if num is not None and num > 0:
#             return True, num
    
#     elif field_type == "text":
#         if field_name == "Bank":
#             bank_name = customer_response.strip().upper()
#             if len(bank_name) > 1:
#                 return True, bank_name
        
#         elif field_name == "Customer Name":
#             validated = validate_full_name(customer_response, silent=True)
#             if validated:
#                 return True, validated
        
#         elif field_name == "DOB":
#             validated = validate_dob(customer_response, silent=True)
#             if validated:
#                 return True, validated
        
#         elif field_name == "Pincode":
#             m = re.search(r"\b(\d{6})\b", customer_response)
#             if m and validate_pincode(m.group(1)):
#                 return True, m.group(1)
        
#         elif field_name == "Property Type":
#             m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", 
#                          customer_response, re.IGNORECASE)
#             if m:
#                 return True, m.group(1).title()
        
#         elif field_name == "Company":
#             company_name = customer_response.strip().title()
#             if len(company_name) >= 2:
#                 return True, company_name
    
#     elif field_type == "yesno":
#         if re.search(r"\b(yes|yep|yeah|ya)\b", response_lower):
#             return True, "yes"
#         elif re.search(r"\b(no|nah|nope)\b", response_lower):
#             return True, "no"
    
#     elif field_type == "appointment":
#         try:
#             cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_response, flags=re.IGNORECASE)
#             dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
#             now = datetime.now()
            
#             if 'tomorrow' in response_lower and dt.date() == now.date():
#                 dt = dt + timedelta(days=1)
            
#             if dt <= now + timedelta(minutes=5):
#                 return False, None
            
#             appt = dt.strftime("%d-%m-%Y %I:%M %p")
#             return True, appt
#         except:
#             # Accept raw input if it looks like a date/time
#             if any(word in response_lower for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm"]):
#                 return True, customer_response.strip().title()
    
#     return False, None

# def chatbot_question_suggestion_flow():
#     """
#     New chatbot flow with question suggestions
#     """
#     conversation_summary = {}
#     asked_questions = set()  # Track which questions have been asked
    
#     print("Agent: Hello! I'm calling from ABC Housing Finance. We help customers transfer their existing home loans to get better rates and terms.")
#     print()
    
#     try:
#         # Initialize all fields in conversation summary
#         for q in QUESTION_BANK:
#             if q["field"] not in conversation_summary:
#                 conversation_summary[q["field"]] = {"raw": None, "parsed": None}
        
#         while True:
#             # Check if all questions are answered
#             unanswered = [q for q in QUESTION_BANK 
#                          if q["id"] not in asked_questions 
#                          and conversation_summary[q["field"]].get("parsed") is None]
            
#             if not unanswered:
#                 print("\n All questions have been answered!")
#                 break
            
#             # Suggest 3 random questions
#             suggestions = suggest_random_questions(asked_questions, conversation_summary, num_suggestions=3)
            
#             if not suggestions:
#                 break
            
#             print("\n" + "="*60)
#             print(" SUGGESTED QUESTIONS FOR AGENT:")
#             for idx, q in enumerate(suggestions, 1):
#                 print(f"   {idx}. {q['question']}")
#             print("="*60)
#             print()
            
#             # Get input: Agent's question + Customer's response
#             print("Please enter the question the agent asked followed by the customer's response:")
#             print("Format: [Agent's Question?] [Customer's Response]")
#             print("        OR [Agent's Question] | [Customer's Response]")
#             print("(Or type 'exit' to quit)")
#             print()
            
#             user_input = input("Input: ").strip()
            
#             if user_input.lower() in ["exit", "quit", "stop"]:
#                 print("\nAgent: Thank you for your time. Have a great day!")
#                 raise SystemExit()
            
#             # Parse the input - support two formats:
#             # 1. "Question? Answer" (preferred)
#             # 2. "Question | Answer" (alternative)
#             agent_question = None
#             customer_response = None
            
#             if "?" in user_input:
#                 # Split on the first question mark
#                 parts = user_input.split("?", 1)
#                 if len(parts) == 2:
#                     agent_question = (parts[0] + "?").strip()
#                     customer_response = parts[1].strip()
#             elif "|" in user_input:
#                 # Fall back to pipe separator
#                 parts = user_input.split("|", 1)
#                 agent_question = parts[0].strip()
#                 customer_response = parts[1].strip()
            
#             if not agent_question or not customer_response:
#                 print("⚠️ Invalid format. Please use one of:")
#                 print("   • Question? Answer")
#                 print("   • Question | Answer")
#                 continue
            
#             # Check for out-of-box response
#             if detect_out_of_box_response(customer_response):
#                 print("\n Detected out-of-box response/objection...")
#                 oob_response = handle_out_of_box_question(customer_response)
#                 print(f"\nAgent: {oob_response}")
#                 print()
#                 # Don't mark question as done, allow re-asking
#                 continue
            
#             # Detect which question was asked (search ALL questions, not just suggestions)
#             asked_q_obj = detect_asked_question(agent_question, QUESTION_BANK)
            
#             if not asked_q_obj:
#                 print("⚠️ Could not identify the question asked.")
#                 print("   Tip: Try to use keywords from the question or rephrase it.")
#                 continue
            
#             # Mark question as asked
#             asked_questions.add(asked_q_obj["id"])
            
#             # Extract answer from customer response
#             success, value = extract_field_from_response(asked_q_obj, customer_response, conversation_summary)
            
#             if success:
#                 field_name = asked_q_obj["field"]
#                 conversation_summary[field_name] = {
#                     "raw": customer_response,
#                     "parsed": value
#                 }
                
#                 # Acknowledge
#                 if value == "N/A":
#                     print(f"\n✓ Noted: {field_name} - Not Available")
#                 elif isinstance(value, (int, float)):
#                     if field_name in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
#                         words = format_money_in_words(value)
#                         print(f"\n✓ Understood: {field_name} as {words}")
#                     elif field_name == "ROI":
#                         print(f"\n✓ Understood: Interest Rate as {value}%")
#                     else:
#                         print(f"\n✓ Understood: {field_name} as {value}")
#                 else:
#                     print(f"\n✓ Understood: {field_name} as {value}")
                
#                 # Show all extracted fields so far (one below the other)
#                 print("\n" + "-"*60)
#                 print("📝 EXTRACTED FIELDS SO FAR:")
#                 print("-"*60)
#                 for key, val_dict in conversation_summary.items():
#                     parsed_val = val_dict.get("parsed")
#                     if parsed_val is not None and parsed_val != "N/A":
#                         if isinstance(parsed_val, (int, float)):
#                             if key in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
#                                 print(f"   • {key}: ₹{parsed_val:,.0f}")
#                             elif key == "ROI":
#                                 print(f"   • {key}: {parsed_val}%")
#                             else:
#                                 print(f"   • {key}: {parsed_val}")
#                         else:
#                             print(f"   • {key}: {parsed_val}")
#                 print("-"*60)
                
#                 # Show progress
#                 total_questions = len(QUESTION_BANK)
#                 answered = len(asked_questions)
#                 print(f"\n📊 Progress: {answered}/{total_questions} questions answered")
#             else:
#                 print(f"\n Could not extract valid answer for {asked_q_obj['field']}. Please try again.")
#                 # Remove from asked questions so it can be suggested again
#                 asked_questions.discard(asked_q_obj["id"])
        
#         # Final Summary
#         print("\n" + "="*60)
#         print(" CONVERSATION SUMMARY")
#         print("="*60)
#         for key, value in conversation_summary.items():
#             parsed_value = value.get("parsed") if isinstance(value, dict) else value
#             if parsed_value is not None:
#                 print(f"{key}: {parsed_value}")
#         print("="*60)
        
#         print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
#         print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
#         print("\nAgent: Thank you for your time. Have a great day ahead!")
    
#     except SystemExit:
#         return

# # ---------------------
# # Main conversation flow
# # ---------------------
# def chatbot_uploaded_flow():
#     conversation_summary = {}
#     try:
#         interested = {
#             "Interested": {"type": "yesno"}
#         }
#         ask_multi_fields(
#             "Hello! I'm calling from ABC Housing Finance. Are you exploring a new home loan, or are you looking to transfer your existing home loan?",
#             interested,
#             conversation_summary
#         )

#         # A) Bank + EMI + EMIs Paid
#         bank_loan_fields = {
#             "Bank": {"type": "text", "text_field": "bank"},
#             "EMI": {"type": "numeric", "numeric_type": "money"},
#             "EMIs Paid": {"type": "numeric", "numeric_type": "plain"}
#         }
#         ask_multi_fields(
#             "Could you please share the Bank Name where your current loan is, your EMI Amount, and roughly how many EMIs you've already paid?",
#             bank_loan_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # B) Sanctioned Amount + Outstanding
#         sanctioned_fields = {
#             "Sanctioned Amount": {"type": "numeric", "numeric_type": "money"},
#             "Outstanding": {"type": "numeric", "numeric_type": "money"}
#         }
#         ask_multi_fields(
#             "Do you remember your Sanctioned Amount and your Current Outstanding Balance?",
#             sanctioned_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # C) Tenure + ROI
#         tenure_fields = {
#             "Tenure": {"type": "numeric", "numeric_type": "plain"},
#             "ROI": {"type": "numeric", "numeric_type": "roi"}
#         }
#         ask_multi_fields(
#             "What's the Loan Tenure you've opted for (in years) and your Current Rate of Interest?",
#             tenure_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # D) Pincode + Property Type + Property Value
#         property_fields = {
#             "Pincode": {"type": "text", "text_field": "pincode"},
#             "Property Type": {"type": "text"},
#             "Property Value": {"type": "numeric", "numeric_type": "money"}
#         }
#         ask_multi_fields(
#             "Can you please tell me your property's PIN code, the type of property (like an apartment, villa, or independent house), and the approximate market value?",
#             property_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # E) Name + DOB
#         personal_fields = {
#             "Customer Name": {"type": "text", "text_field": "name"},
#             "DOB": {"type": "validator", "validator": validate_dob}
#         }
#         ask_multi_fields(
#             "May I have your Full Name and Date of Birth?",
#             personal_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # F) Employer
#         emp_fields = {
#             "Company": {"type": "text"}
#         }
#         ask_multi_fields(
#             "Could you tell me your company's name?",
#             emp_fields,
#             conversation_summary,
#             optional_subfields=set() 
#         )

#         # G) Salary
#         income_fields = {
#             "Salary": {"type": "numeric", "numeric_type": "money"}
#         }
#         ask_multi_fields(
#             "What is your monthly salary?",
#             income_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # H) Other Loan Status
#         other_status_fields = {
#             "Other Loan Status": {"type": "yesno"}
#         }
#         ask_multi_fields(
#             "Do you currently have any Other Ongoing Loans (yes/no)?",
#             other_status_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )
        
#         # I) Appointment
#         appointment_fields = {"Appointment": {"type": "appointment"}}
#         ask_multi_fields(
#             "Finally, can you suggest a suitable Date and Time for a meeting with our Sales Manager?",
#             appointment_fields,
#             conversation_summary,
#             optional_subfields=set()
#         )

#         # Final Summary
#         print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
#         print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
#         print("\n--- Conversation Summary ---")
#         for key, value in conversation_summary.items():
#             parsed_value = value.get("parsed") if isinstance(value, dict) else value
#             print(f"{key}: {parsed_value}")

#         print("\nAgent: Thank you for your time. Have a great day ahead!")

#     except SystemExit:
#         return

# if __name__ == "__main__":
#     # Use the new question-based suggestion flow
#     chatbot_question_suggestion_flow()
    
#     # To use the old flow instead, uncomment the line below:
#     # chatbot_uploaded_flow()



import re
import copy
import json
import logging
from datetime import datetime, timedelta
from dateutil import parser
from llama_calling import get_followup_question
import threading, time
from word2number import w2n

# --- SETUP AND CONSTANTS ---
logging.getLogger("span_marker").setLevel(logging.ERROR)

def keep_llama_alive():
    while True:
        try:
            get_followup_question("ping")
        except Exception as e:
            print("⚠️ LLaMA keep-alive failed:", e)
        time.sleep(300)

threading.Thread(target=keep_llama_alive, daemon=True).start()

# ---------------------
# GEMINI EXTRACTION (Direct Import from gemini_extraction.py)
# ---------------------

# Import Gemini extraction
try:
    from gemini_extraction import run_llm as gemini_extract
    GEMINI_EXTRACTION_AVAILABLE = True
    print("✅ Gemini extraction module loaded successfully")
except ImportError as e:
    print(f"⚠️ Gemini extraction not available: {e}")
    GEMINI_EXTRACTION_AVAILABLE = False

# Field name mapping: Gemini camelCase → System names
GEMINI_TO_SYSTEM_MAP = {
    "name": "Customer Name",
    "bankName": "Bank",
    "loanType": "Loan Type",  # Added - was missing
    "rateOfInterest": "ROI",
    "sanctionAmount": "Sanctioned Amount",
    "EMI": "EMI",
    "CIBILScore": "CIBIL Score",
    "tenure": "Tenure",
    "outstandingAmount": "Outstanding",
    "otherObligations": "Other Loan Status",
    "companyName": "Company",
    "designation": "Customer Designation",
    "salary": "Salary",
    "dateOfBirth": "DOB",
    "age": "DOB",  # Added - Gemini might extract age
    "propertyMarketValue": "Property Value",
    "propertyPincode": "Pincode",
    "pincode": "Pincode",  # Added - alternate field name
    "propertyLocation": "Property Location",
    "propertyType": "Property Type",
    "adharCard": "Aadhar Card",
    "panCard": "PAN Card",
    "salarySlip": "Salary Slip",
    "bankStatement6Months": "Bank Statement",
    "saleDeedCopy": "Sale Deed",
    "meetingDate": "Meeting Date",
    "meetingTime": "Meeting Time",
    "emisPaid": "EMIs Paid",  # Added - was missing
    "EMIsPaid": "EMIs Paid"
}

def llm_extract_fields(customer_input: str, missing_fields: list, conversation_summary: dict):
    """
    Use Gemini extraction from gemini_extraction.py
    Converts result to match system field names
    Returns a dictionary of field: value pairs.
    """
    if not missing_fields or len(customer_input.split()) < 2:
        return {}
    
    # Use Gemini extraction only
    if not GEMINI_EXTRACTION_AVAILABLE:
        print("❌ Gemini extraction not available - cannot extract fields")
        return {}
    
    try:
        # Generate a unique conversation ID based on session context
        import hashlib
        session_data = str(conversation_summary)
        conversation_id = hashlib.md5(session_data.encode()).hexdigest()[:8]
        
        # Call Gemini extraction
        print(f"\n{'='*60}")
        print(f"🤖 GEMINI EXTRACTION CALL")
        print(f"{'='*60}")
        print(f"Conversation ID: {conversation_id}")
        print(f"Input Text: {customer_input}")
        print(f"Missing Fields: {missing_fields}")
        print(f"Calling gemini_extract()...")
        
        result = gemini_extract(conversation_id, customer_input)
        
        print(f"\n📊 GEMINI RESULT:")
        print(f"Result Type: {type(result)}")
        print(f"Result Keys: {result.keys() if isinstance(result, dict) else 'Not a dict'}")
        print(f"Full Result: {json.dumps(result, indent=2)}")
        
        # Extract the data
        extracted_gemini = result.get("extraction", {})
        print(f"\n📦 Extracted from Gemini (camelCase): {extracted_gemini}")
        
        # Convert Gemini field names to system field names
        extracted_system = {}
        for gemini_field, value in extracted_gemini.items():
            system_field = GEMINI_TO_SYSTEM_MAP.get(gemini_field, gemini_field)
            print(f"  Converting: {gemini_field} → {system_field} = {value}")
            # Only include if it's in the requested missing fields and not marked as "Invalid"
            if system_field in missing_fields and value != "Invalid":
                extracted_system[system_field] = value
                print(f"    ✓ Included (in missing_fields)")
            else:
                reason = "Invalid" if value == "Invalid" else "Not in missing_fields"
                print(f"    ✗ Skipped ({reason})")
        
        print(f"\n✅ Final System Fields: {extracted_system}")
        print(f"{'='*60}\n")
        return extracted_system
        
    except Exception as e:
        print(f"\n❌ GEMINI EXTRACTION ERROR:")
        print(f"Error Type: {type(e).__name__}")
        print(f"Error Message: {e}")
        import traceback
        print("\nFull Traceback:")
        traceback.print_exc()
        print(f"{'='*60}\n")
        return {}


def validate_llm_field(field_name: str, value, conversation_summary: dict, original_input: str = ""):
    """
    Validate and convert LLM-extracted field values.
    Returns (is_valid, processed_value) tuple.
    """
    if value is None:
        return False, None
    
    try:
        # Numeric validations
        if field_name == "Salary":
            val = float(value)
            return (val > 5000), val
        
        elif field_name == "EMI":
            val = float(value)
            return (val >= 500), val
        
        elif field_name == "Sanctioned Amount":
            val = float(value)
            if val <= 0:
                return False, None
            # Check against existing Outstanding
            out = conversation_summary.get("Outstanding", {}).get("parsed")
            if out and val < out:
                print(f"⚠️ LLM: Sanctioned amount (₹{val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}).")
                return False, None
            return True, val
        
        elif field_name == "Outstanding":
            val = float(value)
            if val <= 0:
                return False, None
            # Check against existing Sanctioned Amount
            sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
            if sanc and val > sanc:
                print(f"⚠️ LLM: Outstanding (₹{val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}).")
                return False, None
            return True, val
        
        elif field_name == "Property Value":
            val = float(value)
            return (val >= 0), val
        
        elif field_name == "ROI":
           val = float(value)
           return (1.0 <= val <= 25.0), val
        
        elif field_name == "Tenure":
            val = int(float(value))
            return (1 <= val <= 30), val

        # elif field_name == "Job Tenure":
        #     try:
        #         val = int(float(value))
        #     except:
        #         return False, None

        #     # Acceptable range
        #     is_valid_range = (1 <= val <= 30)

        #     # Keywords that indicate job tenure (NOT total experience)
        #     tenure_keywords = [
        #         "job tenure", "current job", "years in current job",
        #         "tenure", "current company", "current employer",
        #         "same company", "job stability", "for"
        #     ]

        #     # Check if the user actually mentioned job tenure-like info
        #     mentioned_in_input = any(k in original_input.lower() for k in tenure_keywords)

        #     if is_valid_range:
        #         if not mentioned_in_input:
        #             print(f"⚠️ LLM Job Tenure '{val}' rejected: not mentioned in user input.")
        #             return False, None

        #     return is_valid_range, val

        elif field_name == "EMIs Paid":
            val = int(float(value))
            return (val >= 0), val
        
        # Text validations
        elif field_name == "Customer Name":
            validated = validate_full_name(str(value), silent=True)
            return (validated is not None), validated
        
        elif field_name == "DOB":
            # 1. Check if DOB keywords were present in the original input
            dob_keywords = ["dob", "date of birth", "born on", "birth date", "age"]
            is_mentioned_in_input = any(kw in original_input.lower() for kw in dob_keywords)

            # If the user did not mention DOB or Age, reject the LLM's guess
            if not is_mentioned_in_input:
                print(f"⚠️ LLM DOB/Age rejected: keyword not explicitly mentioned in input.")
                return False, None
            
            # 2. Proceed with the actual validation (which now handles age input from Step 1)
            validated = validate_dob(str(value), silent=True)
            
            if validated is None:
                # Validation failed - show detailed error (and possibly reject the LLM output)
                validate_dob(str(value), silent=False)
                return False, None
            
            return True, validated

        elif field_name == "Pincode":
            # CRITICAL: Pincode must be EXACTLY in the original input
            # Don't allow LLM to invent/complete pincodes
            val_str = str(value).strip()
            if not validate_pincode(val_str):
                return False, None
            # Check if the exact pincode appears in the original input
            if val_str not in original_input:
                print(f"⚠️ LLM pincode {val_str} not found in input. Rejecting.")
                return False, None
            return True, val_str
        
        elif field_name == "Bank":
            val = str(value).strip().upper()
            return (len(val) > 1 and len(val.split()) <= 3), val
        
        elif field_name == "Company":
            val = str(value).strip().title()
            return (len(val) >= 2 and len(val.split()) <= 5), val
        
        # Inside validate_llm_field (around line 431)

        elif field_name == "Property Type":
            val = str(value).strip().title()
            valid_types = ["apartment", "villa", "independent house", "flat", "house", "residential", "commercial"]
            val_lower = val.lower() 
            
            is_valid_type = any(t in val_lower for t in valid_types)
            
            if is_valid_type:
                is_mentioned_in_input = any(t in original_input.lower() for t in valid_types)
                
                if not is_mentioned_in_input:
                    print(f"⚠️ LLM Property Type '{val}' rejected: not mentioned in input.")
                    return False, None
            
            return is_valid_type, val
        
        elif field_name == "Other Loan Status":
            val = str(value).lower()
            return val in ["yes", "no"], val
        
        elif field_name == "Meeting Date":
            # Validate meeting date (date only, no time)
            val_str = str(value).strip()
            if not val_str:
                return False, None
            
            # Accept common date formats
            if any(word in val_str.lower() for word in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "tomorrow", "next", "today", "nov", "dec", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct"]):
                return True, val_str
            
            # Try to validate it's a date
            try:
                cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', val_str, flags=re.IGNORECASE)
                dt = parser.parse(cleaned, fuzzy=True, dayfirst=False)
                return True, val_str  # Return original format, not reformatted
            except:
                return False, None
        
        elif field_name == "Meeting Time":
            # Validate meeting time (time only, no date)
            val_str = str(value).strip()
            if not val_str:
                return False, None
            
            # Accept common time formats
            if re.search(r'\d+\s*(?:am|pm|AM|PM|:)', val_str, re.IGNORECASE) or any(word in val_str.lower() for word in ["morning", "afternoon", "evening", "noon"]):
                return True, val_str
            
            return False, None
        
        # Default: accept any non-empty value
        return True, value
        
    except (ValueError, TypeError):
        return False, None


# ---------------------
# Helper functions (existing)
# ---------------------

def extract_number_from_text(text: str, numeric_type="money") -> float:
    text = text.lower().replace(",", "").strip()
    text_cleaned = text.lower().replace("₹", "").replace("$", "").replace("usd", "").replace("inr", "").replace("gbp", "").replace("rs", "").replace("rupees", "").replace(",", "").strip()
    
    if re.search(r'negative|minus|\-|below zero|less than zero', text_cleaned):
        return None

    number = None
    unit = None

    match = re.search(r"(\d+(\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|l|crore|cr|crs)?", text_cleaned)
    if match:
        try:
            number = float(match.group(1))
            unit = match.group(3)
        except ValueError:
            return None
    else:
        words_only = re.sub(r'[^a-z\s]', '', text.lower()) 
        try:
            if not words_only.strip():
                return None
            number = float(w2n.word_to_num(words_only))
            unit = None
        except:
            return None

    if number is None or number < 0:
        return None

    if numeric_type == "money" and unit:
        if unit in ["k", "thousand"]:
            number *= 1_000
        elif unit in ["lakh", "lakhs", "lac", "l"]:
            number *= 100_000
        elif unit in ["crore", "crores", "cr"]:
            number *= 10_000_000

    if numeric_type in ["plain"]: 
        return int(number)
    elif numeric_type in ["roi"]: 
        return float(number)

    return number

def validate_pincode(pin_str):
    try:
        return bool(re.fullmatch(r"\d{6}", str(int(float(pin_str)))))
    except:
        return False

def validate_full_name(name_str: str, silent=False):
    name_str = name_str.strip()
    words = name_str.split()
    if len(words) < 2:
        if not silent:
            print("Agent: Please provide both first and last name.")
        return None
    if any(len(w.replace('.', '')) < 2 for w in words):
        if not all(len(w) == 2 and w.endswith('.') for w in words[:-1]) and len(words[-1]) < 2:
            if not silent:
                print("Agent: Please enter a valid full name (not initials only).")
            return None
    for word in words:
        if not all(ch.isalpha() or ch in ["-", "'", "."] for ch in word):
            if not silent:
                print("Agent: Name can only contain letters, hyphens, apostrophes, or dots.")
            return None
    return " ".join(w.capitalize() for w in words)

def validate_dob(dob_str, silent=False):
    dob_str = dob_str.lower().strip()
    
    # Check for direct age input (e.g., "30" or "i am 30")
    age_match = (
        re.search(r"\b(?:i\s*am|i'm|my\s*age\s*is|age\s*is)\s*(\d{1,2})\b", dob_str, flags=re.IGNORECASE)
        or
        re.search(r"\b(\d{1,2})\s*(?:years?\s*old|years?|y\.o\.)\b", dob_str, flags=re.IGNORECASE)
    )
    
    if age_match:
        try:
            age = int(age_match.group(1))
            now = datetime.now()
            
            # Calculate approximate DOB: assume birthday has passed this year
            dt = now.replace(year=now.year - age) 
            
            # Validate age range (18-60)
            if age < 18:
                if not silent and not getattr(validate_dob, "printed", False):
                    print("Agent: You must be at least 18 years old.")
                    validate_dob.printed = True
                return None
            if age > 60:
                if not silent and not getattr(validate_dob, "printed", False):
                    print("Agent: Age must be below 60. Therefore, you are not eligible.")
                    validate_dob.printed = True
                return None
            
            return dt.strftime("%d-%m-%Y")

        except Exception:
            pass # Continue to date parsing if age calculation fails

    # --- Original Date Parsing Logic Starts Here ---
    dob_str = re.sub(r"(?:my\s*dob\s*is|my\s*date\s*of\s*birth\s*is|i\s*was\s*born\s*on|dob\s*is|date\s*of\s*birth\s*is|it'?s|it\s*is|co[-\s_]*applicant'?s?\s*dob\s*is|my\s*co[-\s_]*applicant'?s?\s*dob\s*is|born|on|date\s*of\s*birth)\s*", "", dob_str, flags=re.IGNORECASE)
    dob_str = re.sub(r'(\d+)(st|nd|rd|th)\b', r'\1', dob_str)
    dob_str = re.sub(r'[^a-zA-Z0-9\s/.-]', ' ', dob_str)
    dob_str = re.sub(r'\s+', ' ', dob_str).strip()
    try:
        dt = parser.parse(dob_str, dayfirst=True, fuzzy=True)
        now = datetime.now()
        if dt > now:
            if dt.year > now.year and dt.year < now.year + 10:
                dt = dt.replace(year=dt.year - 100)
            else:
                if not silent and not getattr(validate_dob, "printed", False):
                    print("Agent: The date of birth cannot be in the future.")
                    validate_dob.printed = True
                return None
        age = (now - dt).days // 365
        if age < 18:
            if not silent and not getattr(validate_dob, "printed", False):
                print("Agent: You must be at least 18 years old.")
                validate_dob.printed = True
            return None
        if age > 60:
            if not silent and not getattr(validate_dob, "printed", False):
                print("Agent: Age must be below 60. Therefore, you are not eligible.")
                validate_dob.printed = True
            return None
        return dt.strftime("%d-%m-%Y")
    except Exception:
        if not silent and not getattr(validate_dob, "printed", False):
            print("Agent: Please enter a valid date of birth (e.g., 14-03-1990 or 14th March 1990).")
            validate_dob.printed = True
            
        return None

def is_numeric_value(value):
    return isinstance(value, (int, float))

def format_field_list_natural(field_list):
    if not field_list:
        return ""
    if len(field_list) == 1:
        return f"{field_list[0]}"
    last = field_list[-1]
    rest = field_list[:-1]
    return ', '.join([f"{f}" for f in rest]) + f", and {last}"

def number_to_indian_words(num):
    """
    Convert a number to Indian number system words
    (supports up to crores)
    """
    if num == 0:
        return "zero"
    
    # Handle negative numbers
    if num < 0:
        return "minus " + number_to_indian_words(abs(num))
    
    # Define words for numbers
    ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    teens = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", 
             "sixteen", "seventeen", "eighteen", "nineteen"]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    
    def convert_below_hundred(n):
        if n == 0:
            return ""
        elif n < 10:
            return ones[n]
        elif n < 20:
            return teens[n - 10]
        else:
            return tens[n // 10] + (" " + ones[n % 10] if n % 10 != 0 else "")
    
    def convert_below_thousand(n):
        if n == 0:
            return ""
        elif n < 100:
            return convert_below_hundred(n)
        else:
            return ones[n // 100] + " hundred" + (" " + convert_below_hundred(n % 100) if n % 100 != 0 else "")
    
    # Indian number system: crore, lakh, thousand, hundred
    if num >= 10000000:  # Crores
        crore_part = num // 10000000
        remainder = num % 10000000
        result = convert_below_hundred(crore_part) + " crore"
        if remainder > 0:
            result += " " + number_to_indian_words(remainder)
        return result.strip()
    
    elif num >= 100000:  # Lakhs
        lakh_part = num // 100000
        remainder = num % 100000
        result = convert_below_hundred(lakh_part) + " lakh"
        if remainder > 0:
            result += " " + number_to_indian_words(remainder)
        return result.strip()
    
    elif num >= 1000:  # Thousands
        thousand_part = num // 1000
        remainder = num % 1000
        result = convert_below_hundred(thousand_part) + " thousand"
        if remainder > 0:
            result += " " + number_to_indian_words(remainder)
        return result.strip()
    
    elif num >= 100:  # Hundreds
        return convert_below_thousand(num)
    
    else:
        return convert_below_hundred(num)


def format_money_in_words(amount):
    """
    Format money amount in Indian words with proper structure
    """
    if amount == 0:
        return "zero rupees"
    
    # Round to nearest integer for word conversion
    amount_int = int(round(amount))
    
    words = number_to_indian_words(amount_int)
    return f"rupees {words}"


def get_filled_ack_summary(fields_filled, conversation_summary):
    """
    Updated version with number-to-words conversion
    """
    ack_parts = []
    
    for fk in fields_filled:
        value = conversation_summary[fk]["parsed"]
        
        if fk == "Other Loan Status":
            part = f"Other Loan Status as {'Yes' if value == 'yes' else 'No'}"
        elif value in ["N/A", "Unknown"]:
            part = f"marked {fk} as unknown"
        elif isinstance(value, (int, float)):
            if fk in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value"]:
                # Convert to words
                words = number_to_indian_words(int(value))
                part = f"{fk} as {words} rupees"
            elif fk == "ROI":
                original_value = value
                if value >= 100:
                    value = value / 100
                elif value > 25:
                    value = value / 10
                value = round(value, 2)
                part = f"Interest Rate as {value}%"
            elif fk in ["Tenure", "EMIs Paid"]:
                # Convert years/numbers to words
                words = number_to_indian_words(int(value))
                if fk == "EMIs Paid":
                    part = f"{fk} as {words}"
                else:
                    part = f"{fk} as {words} years"
            else:
                part = f"{fk} noted"
        else:
            part = f"{fk} as {value}"
        
        ack_parts.append(part)

    if not ack_parts:
        return "Acknowledged."
    if len(ack_parts) == 1:
        return f"Understood, {ack_parts[0]}."

    last_part = ack_parts[-1]
    other_parts = ack_parts[:-1]
    
    summary = "Understood " + ', '.join(other_parts) + f", and {last_part}."
    return summary

def implicit_ack(fields_filled, conversation_summary, missing_required):
    ack_summary = get_filled_ack_summary(fields_filled, conversation_summary)
    num_remaining = len(missing_required)
    
    if num_remaining == 0:
        final_message = ack_summary.replace('.', '')
    else:
        fields_str = format_field_list_natural(missing_required)
        
        if num_remaining == 1 and missing_required[0] in ["EMI", "Sanctioned Amount", "Outstanding", "Salary"]:
            transition_phrase = f"Now, can you provide your {missing_required[0].lower()}?"
        elif num_remaining == 1:
            transition_phrase = f"Moving on, what about your {missing_required[0].lower()}?"
        else:
            transition_phrase = f"To continue, please share your {fields_str}."

        final_message = ack_summary.replace('.', '') + f". {transition_phrase}"

    print(f"Agent: {final_message}")

def llm_fallback(text: str, missing_fields_list: list = None):
    try:
        response = get_followup_question(f"The customer said: '{text}'. Can you provide a concise, single-sentence response/next question to keep the conversation going? Focus on the main topic.")
        
        if missing_fields_list:
            fields_str = format_field_list_natural(missing_fields_list)
            response += f" Now, let's get back to your application. Could you please share your {fields_str}?"
        return response
    except Exception:
        return "I'm sorry, I didn't quite catch that. Could you please rephrase or focus on the requested details?"


# ---------------------
# HYBRID DETECTION: Regex + LLM Fallback
# ---------------------

def detect_multiple_answers_regex(text: str, conversation_summary: dict, current_fields: set = None):
    """
    Existing regex-based detection - optimized version
    """
    detected = {}
    txt = text.strip()
    tl = txt.lower()
    current_fields = current_fields or set()

    # ROI detection (Enhanced with boundary checks)
    m_roi = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|p\.a\.|per\s*annum)\b", txt, re.IGNORECASE)
    if not m_roi:
        # More specific pattern with word boundaries to avoid partial matches
        m_roi = re.search(r"\b(?:roi|interest\s*rate|rate\s*of\s*interest|rate)\s*(?:is|:)?\s*(\d+(?:\.\d+)?)\b", txt, re.IGNORECASE)
    if m_roi:
        try:
            val = float(m_roi.group(1))
            if 1.0 <= val <= 25.0:
                detected["ROI"] = val
        except ValueError:
            pass

    # EMIs Paid
    m_emis_paid = re.search(
        r"\b(?:i\s*have\s*|we\s*have\s*)?(?:paid|completed|done|over|finished)\s+(?P<num_val>\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)\s*(?:months?|emis?|installments?)?\b",
        tl,
        re.IGNORECASE
    )
    if m_emis_paid:
        val = m_emis_paid.group("num_val").lower()
        try:
            detected["EMIs Paid"] = int(val) if val.isdigit() else w2n.word_to_num(val)
        except Exception:
            pass
    
    # EMI Amount
    m_emi = re.search(
        r"\b(?:monthly\s+emi|emi\s+amount|installment\s+amount|emi|monthly\s*outgo)\b\s*(?:is|of|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)\b",
        tl,
        re.IGNORECASE
    )
    if m_emi:
        val = extract_number_from_text(m_emi.group(1), "money")
        if val is not None and val >= 500:
            detected["EMI"] = val

    # Sanctioned Amount (with cross-validation)
    m_sanc = re.search(r"(?:sanctioned|loan\s*amount|original\s*loan)\s*(?:amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
    if m_sanc:
        sanctioned_val = extract_number_from_text(m_sanc.group(1), "money")
        if sanctioned_val is not None:
            # Check against existing Outstanding in conversation_summary
            out = conversation_summary.get("Outstanding", {}).get("parsed")
            if out and sanctioned_val < out:
                print(f"⚠️ Warning: Sanctioned amount (₹{sanctioned_val:,.0f}) cannot be less than Outstanding (₹{out:,.0f}). Please verify.")
            else:
                detected["Sanctioned Amount"] = sanctioned_val

    # Outstanding / Balance (with cross-validation)
    m_out = re.search(r"(?:outstanding|balance|due|remaining)\s*(?:loan|rupees|amount)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
    if m_out:
        out_val = extract_number_from_text(m_out.group(1), "money")
        if out_val is not None:
            # Check against existing Sanctioned Amount in conversation_summary
            sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
            if sanc and out_val > sanc:
                print(f"⚠️ Warning: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please verify.")
            else:
                detected["Outstanding"] = out_val
    
    # CRITICAL: Cross-validation when BOTH are detected in the SAME input
    if "Sanctioned Amount" in detected and "Outstanding" in detected:
        sanc_val = detected["Sanctioned Amount"]
        out_val = detected["Outstanding"]
        
        if out_val > sanc_val:
            print(f"⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
            print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance.")
            # Remove both from detected - user needs to re-enter
            del detected["Sanctioned Amount"]
            del detected["Outstanding"]

    # Property Value
    m_prop = re.search(r"(?:property|market\s*value|valuation|estimated\s*value)\s*(?:value)?\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
    if m_prop:
        pv = extract_number_from_text(m_prop.group(1), "money")
        if pv is not None:
            detected["Property Value"] = pv

    # Pincode
    m_pin = re.search(r"\b(\d{6})\b", txt)
    if m_pin and validate_pincode(m_pin.group(1)):
        is_money_context = re.search(r"rupees|lakh|crore|k|thousand|lakhs", tl)
        if not is_money_context:
            detected["Pincode"] = m_pin.group(1)

    # Salary / Monthly Income
    m_sal = re.search(r"(?:salary|monthly\s*income|take[- ]*home|earning|income\s*per\s*month)\s*(?:is|:)?\s*([₹$\s,.\d]+(?:\s*(?:k|thousand|lakh|lac|l|crore|cr|crs))?)", txt, re.IGNORECASE)
    if m_sal:
        sal = extract_number_from_text(m_sal.group(1), "money")
        if sal is not None and sal > 5000:
            detected["Salary"] = sal
            
    # Bank detection
    m_bank = re.search(r"(?:bank|loan\s*from|current\s*bank|lender|i have taken loan from the)\s*(?:name)?\s*(?:is|:)?\s*([A-Za-z&\s.]{2,40}?)(?:\s+and|\s+emi|,|\.|$)", txt, re.IGNORECASE)
    if m_bank:
        detected["Bank"] = m_bank.group(1).strip().upper()
    else:
        m_bank2 = re.search(r"\b(KOTAK|AXIS|PNB|BOB|IDBI|HDFC|ICICI|SBI|YES BANK|BAJAJ)\b", txt, re.IGNORECASE)
        if m_bank2:
            detected["Bank"] = m_bank2.group(0).strip().upper()

    # Name detection
    m_name = re.search(r"(?:my\s*name\s*is|i\s*am|this\s*is|name\s*is|name:)\s+([A-Za-z.'-]+(?:\s+[A-Za-z.'-]+)+)", txt, re.IGNORECASE)
    if m_name:
        validated_name = validate_full_name(m_name.group(1).strip(), silent=True)
        if validated_name:
            detected["Customer Name"] = validated_name

    # DOB detection (with validation)
    validated_dob = validate_dob(txt, silent=True)
    if validated_dob:
        detected["DOB"] = validated_dob
    else:
        # Check if DOB was attempted but failed validation
        dob_keywords = ["dob", "date of birth", "born on", "birth date"]
        has_date_pattern = bool(re.search(r'\d{1,2}[-/.\s]\d{1,2}[-/.\s]\d{2,4}', txt))
        
        if any(kw in tl for kw in dob_keywords) or has_date_pattern:
            # User tried to provide DOB but it failed validation
            # Re-run with silent=False to show the error message
            validate_dob(txt, silent=False)
    
    # Appointment detection (Enhanced with time parsing)
    m_appt = re.search(r"(?:next|this|on)?\s*(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow)\s*(?:at)?\s*(\d{1,2}(?::\d{2})?)\s*(?:am|pm)?", txt, re.IGNORECASE)
    if not m_appt:
        # Try date format: "13th nov", "nov 13", etc. with time
        m_appt = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}(?::\d{2})?)\s*(am|pm)?", txt, re.IGNORECASE)
        if m_appt:
            day = m_appt.group(1)
            month = m_appt.group(2).title()
            time = m_appt.group(3)
            am_pm = m_appt.group(4).upper() if m_appt.group(4) else "PM"
            detected["Appointment"] = f"{day} {month} {time} {am_pm}"
    else:
        day = m_appt.group(1).title()
        time = m_appt.group(2)
        am_pm = re.search(r"pm", txt, re.IGNORECASE).group(0).upper() if re.search(r"pm", txt, re.IGNORECASE) else "AM"
        detected["Appointment"] = f"{day} at {time} {am_pm}".replace("Am", "AM").replace("Pm", "PM")
    
    # Tenure detection (simplified - Job Tenure and Total Experience removed)
    if "Tenure" in current_fields or re.search(r"(?:loan\s*)?tenure|loan\s*period|loan\s*duration", txt, re.IGNORECASE):
        m_ten_y = re.search(r"(\d+)\s*(?:years|yrs|year|y)\b", txt, re.IGNORECASE)
        if m_ten_y:
            tenure_val = int(m_ten_y.group(1))
            if 1 <= tenure_val <= 30:
                detected["Tenure"] = tenure_val

    # Company detection
    m_comp = re.search(r"(?:working\s*at|work\s*at|employed\s*at|company\s*is|employer\s*name\s*is)\s+([A-Za-z0-9&\s.]{2,40}?)(?:\s+and|\s+with|\s+total|,|\.|$)", txt, re.IGNORECASE)
    if m_comp:
        company_name = m_comp.group(1).strip()
        company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
        if len(company_name.split()) <= 5 and len(company_name) >= 1:
            detected["Company"] = company_name.title()

    # Other loan status
    if re.search(r"\b(yes|yep|yeah|ya|ok|okay|sure|of course|i am interested)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
        detected["Other Loan Status"] = "yes"
    elif re.search(r"\b(no|nah|nope|i dont have|i don't have|i do not have|none|nothing|not having)\b", tl) and re.search(r"other.*loan|another.*loan", tl):
        detected["Other Loan Status"] = "no"

    return detected


def detect_multiple_answers(text: str, conversation_summary: dict, current_fields: set = None):
    """
    HYBRID APPROACH: Regex first, then LLM fallback for missing fields
    """
    detected = {}
    current_fields = current_fields or set()
    
    # STAGE 1: Fast regex extraction
    detected = detect_multiple_answers_regex(text, conversation_summary, current_fields)
    
    # STAGE 2: LLM fallback for missing current fields
    # Only use LLM if:
    # - There are current fields we're looking for
    # - We didn't find them all with regex
    # - The input is substantial enough (not just "yes" or a number)
    
    missing_current = current_fields - set(detected.keys())
    
    if missing_current and len(text.split()) >= 3:  # At least 3 words for LLM
        print("🤖 Using LLM to extract additional fields...")
        llm_detected = llm_extract_fields(text, list(missing_current), conversation_summary)
        
        # Validate and merge LLM results
        for field, value in llm_detected.items():
            if field in missing_current:
                is_valid, processed_value = validate_llm_field(field, value, conversation_summary, text)
                if is_valid:
                    detected[field] = processed_value
                    print(f"✓ LLM extracted: {field} = {processed_value}")
    
    # STAGE 3: Final cross-validation for Sanctioned + Outstanding when both present
    if "Sanctioned Amount" in detected and "Outstanding" in detected:
        sanc_val = detected["Sanctioned Amount"]
        out_val = detected["Outstanding"]
        
        if out_val > sanc_val:
            print(f"\n⚠️ Validation Error: Outstanding (₹{out_val:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc_val:,.0f}).")
            print("Agent: Please provide the correct Sanctioned Amount and Outstanding Balance. They don't seem right.")
            # Remove both - user needs to re-enter with correct values
            del detected["Sanctioned Amount"]
            del detected["Outstanding"]
    
    return detected


# ---------------------
# ask_multi_fields (Modified to use hybrid detection)
# ---------------------
def ask_multi_fields(prompt: str, fields: dict, conversation_summary: dict, optional_subfields: set = None):
    optional_subfields = optional_subfields or set()
    required_fields = {k for k in fields.keys() if k not in optional_subfields}

    for k in fields.keys():
        if k not in conversation_summary:
            conversation_summary[k] = {"raw": None, "parsed": None}

    print(f"Agent: {prompt}")
    
    while True:
        all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
                    
        customer_input = input("Customer: ").strip()
        tl = customer_input.lower()

        if not customer_input:
            print("Agent: Please provide an answer.")
            continue

        if tl in ["exit", "stop", "quit", "no i am not interested", "i am not interested", "not interested", "bye", "no i don't have any",  "no i dont have any"]:
            print("Agent: Thank you for your time today. We respect your decision. Have a nice day ahead.")
            raise SystemExit()

        all_missing_fields = {k for k in fields.keys() if conversation_summary[k].get("parsed") is None}
        
        # 1. Check for "I Don't Know" / Skip Intent
        skip_keywords = ["i don't know", "i dont know", "don't remember", "forgot", "not sure", "don't have", "not relevant", "idk", "no i don't have any",  "no i dont have any"]
        if any(kw in tl for kw in skip_keywords) and all_missing_fields:
            skipped_field = list(all_missing_fields)[0]
            conversation_summary[skipped_field] = {"raw": customer_input, "parsed": "N/A"}
            fields_filled_in_turn = [skipped_field]
            
        else:
            # 2. HYBRID DETECTION: Process with regex + LLM
            detected = detect_multiple_answers(customer_input, conversation_summary, current_fields=all_missing_fields)
            fields_filled_in_turn = []
            for fk in fields.keys():
                if fk in detected and conversation_summary[fk].get("parsed") is None:
                    conversation_summary[fk] = {"raw": customer_input, "parsed": detected[fk]}
                    fields_filled_in_turn.append(fk)

            # 3. Single-Field Parsing (Contextual Bare Answer Handling)
            if not fields_filled_in_turn and not any(kw in tl for kw in skip_keywords):
                for fk in all_missing_fields:
                    if conversation_summary[fk]["parsed"] is not None:
                        continue

                    meta = fields[fk]
                    ftype = meta.get("type", "text")

                    if ftype == "numeric":
                        is_bare_number_input = bool(re.fullmatch(r"([0-9\.,]+\s*(?:k|thousand|lakh|lac|l|crore|cr|crs)?)\s*", customer_input, re.IGNORECASE))
                        if is_bare_number_input or (len(customer_input.split()) < 3 and re.search(r"(\d+|one|two|...|hundred)", customer_input, re.IGNORECASE)):
                            
                            num = extract_number_from_text(customer_input, meta.get("numeric_type", "money"))
                            
                            # Cross-Validation Checks
                            if fk == "Outstanding":
                                sanc = conversation_summary.get("Sanctioned Amount", {}).get("parsed")
                                if sanc and num and num > sanc:
                                    print(f"Agent: Outstanding amount (₹{num:,.0f}) cannot be greater than Sanctioned Amount (₹{sanc:,.0f}). Please provide a valid outstanding amount.")
                                    continue
                            elif fk == "Sanctioned Amount":
                                out = conversation_summary.get("Outstanding", {}).get("parsed")
                                if out and num is not None and num < out:
                                    print(f"Agent: Sanctioned Amount (₹{num:,.0f}) cannot be less than Outstanding amount (₹{out:,.0f}). Please provide a valid sanctioned amount.")
                                    continue
                            
                            if fk == "Tenure" and num is not None and (num < 1 or num > 30):
                                print(f"Agent: Please provide a realistic value for {fk} in years (1-30).")
                                continue
                            
                            if num is not None and num > 0:
                                conversation_summary[fk] = {"raw": customer_input, "parsed": num}
                                fields_filled_in_turn.append(fk)
                                break
                        
                    # Text/Validator fields
                    elif ftype == "text" or meta.get("validator") == validate_dob:
                        if meta.get("text_field") == "name":
                            validated = validate_full_name(customer_input, silent=True)
                            if validated:
                                conversation_summary[fk] = {"raw": customer_input, "parsed": validated}
                                fields_filled_in_turn.append(fk)
                                break
                        
                        elif meta.get("text_field") == "pincode":
                            m = re.search(r"\b(\d{6})\b", customer_input)
                            if m and validate_pincode(m.group(1)):
                                p = m.group(1)
                                conversation_summary[fk] = {"raw": customer_input, "parsed": p}
                                fields_filled_in_turn.append(fk)
                                break
                            else:
                                print("Agent: Please provide a valid 6-digit PIN code.")
                                continue
                            
                        elif fk == "Property Type":
                            m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", customer_input, re.IGNORECASE)
                            if m:
                                conversation_summary[fk] = {"raw": customer_input, "parsed": m.group(1).title()}
                                fields_filled_in_turn.append(fk)
                                break
                            
                        elif fk == "Bank":
                            bank_name = customer_input.strip().upper()
                            if len(bank_name) > 1 and len(bank_name.split()) <= 3: 
                                conversation_summary[fk] = {"raw": customer_input, "parsed": bank_name}
                                fields_filled_in_turn.append(fk)
                                break
                        
                        elif fk == "Company":
                            company_name = customer_input.strip()
                            company_name = re.sub(r'^(my company is|i work at|i work for|company is|employer is)\s+', '', company_name, flags=re.IGNORECASE).strip()
                            if len(company_name.split()) <= 5 and len(company_name) >= 2:
                                conversation_summary[fk] = {"raw": customer_input, "parsed": company_name.title()}
                                fields_filled_in_turn.append(fk)
                                break

                        elif fk == "DOB":
                            validated_dob = validate_dob(customer_input, silent=True)
                            if validated_dob:
                                conversation_summary[fk] = {"raw": customer_input, "parsed": validated_dob}
                                fields_filled_in_turn.append(fk)
                                break
                            else:
                                # Show specific error message
                                validate_dob(customer_input, silent=False)
                                continue
                        
                    # Yes/no field
                    elif meta.get("type") == "yesno":
                        tl_yn = customer_input.lower()
                        if re.search(r"\b(yes|yep|yeah|ya)\b", tl_yn):
                            conversation_summary[fk] = {"raw": customer_input, "parsed": "yes"}
                            fields_filled_in_turn.append(fk)
                            break
                        elif re.search(r"\b(no|nah|nope)\b", tl_yn):
                            conversation_summary[fk] = {"raw": customer_input, "parsed": "no"}
                            fields_filled_in_turn.append(fk)
                            break

                    # Appointment field
                    elif meta.get("type") == "appointment":
                        try:
                            cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_input, flags=re.IGNORECASE)
                            dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
                            now = datetime.now()
                            
                            if dt.date() == now.date() and 'tomorrow' in cleaned_input.lower():
                                dt = dt + timedelta(days=1)
                                
                            if dt <= now + timedelta(minutes=5):
                                print("Agent: Please provide a date and time that is in the future. (e.g., Tomorrow 2 PM)")
                                continue
                                
                            appt = dt.strftime("%d-%m-%Y %I:%M %p")
                            conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
                            fields_filled_in_turn.append(fk)
                            break
                            
                        except Exception:
                            if any(word in customer_input.lower() for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm", "nov", "dec", "jan"]):
                                appt = customer_input.strip().title()
                                conversation_summary[fk] = {"raw": customer_input, "parsed": appt}
                                fields_filled_in_turn.append(fk)
                                break
                            pass

        
        # Re-check missing required fields
        missing_required = [k for k in required_fields if conversation_summary[k].get("parsed") is None]

        if not missing_required:
            if fields_filled_in_turn:
                implicit_ack(fields_filled_in_turn, conversation_summary, []) 
            break

        # Acknowledgment for fields just filled
        if fields_filled_in_turn:
            implicit_ack(fields_filled_in_turn, conversation_summary, missing_required)
            continue
                
        # If nothing was filled -> LLM Fallback or validation error
        if not fields_filled_in_turn:
            text = customer_input.lower().strip()
            question_words = ["what", "why", "how", "when", "where", "who", "?"]
            required_keywords = [fld.replace("_", " ") for fld in missing_required]
            touches_field = any(kw in text for kw in required_keywords)
            oob_question = any(q in text for q in question_words)

            if touches_field:
                print("Agent: Please provide a valid input.")
                continue

            if oob_question:
                llm_response = llm_fallback(customer_input, missing_fields_list=missing_required)
                print(f"Agent: {llm_response}")
                continue

            print("Agent: Please provide a valid input.")
            continue


# ---------------------
# NEW QUESTION-BASED WORKFLOW
# ---------------------
import random

# Define all 20 questions with their field mappings
QUESTION_BANK = [
    {
        "id": "q1",
        "question": "Which bank is your current loan with?",
        "field": "Bank",
        "type": "text"
    },
    {
        "id": "q2",
        "question": "What is the monthly EMI you are currently paying?",
        "field": "EMI",
        "type": "numeric"
    },
    {
        "id": "q3",
        "question": "Approximately how many EMIs have you already paid?",
        "field": "EMIs Paid",
        "type": "numeric"
    },
    {
        "id": "q4",
        "question": "What was the Sanctioned Loan Amount?",
        "field": "Sanctioned Amount",
        "type": "numeric"
    },
    {
        "id": "q5",
        "question": "How much is your current Outstanding Loan Balance?",
        "field": "Outstanding",
        "type": "numeric"
    },
    {
        "id": "q6",
        "question": "What is the total loan tenure (in years)?",
        "field": "Tenure",
        "type": "numeric"
    },
    {
        "id": "q7",
        "question": "What is your current Rate of Interest?",
        "field": "ROI",
        "type": "numeric"
    },
    {
        "id": "q8",
        "question": "What is the PIN code of your property?",
        "field": "Pincode",
        "type": "text"
    },
    {
        "id": "q9",
        "question": "What type of property is it (apartment, villa, independent house, etc.)?",
        "field": "Property Type",
        "type": "text"
    },
    {
        "id": "q10",
        "question": "What is the approximate market value of your property?",
        "field": "Property Value",
        "type": "numeric"
    },
    {
        "id": "q11",
        "question": "May I know your full name?",
        "field": "Customer Name",
        "type": "text"
    },
    {
        "id": "q12",
        "question": "What is your Date of Birth?",
        "field": "DOB",
        "type": "text"
    },
    {
        "id": "q13",
        "question": "What is the name of your current company?",
        "field": "Company",
        "type": "text"
    },
    {
        "id": "q14",
        "question": "What is your monthly salary?",
        "field": "Salary",
        "type": "numeric"
    },
    {
        "id": "q15",
        "question": "Do you currently have any other ongoing loans/obligations (yes/no)?",
        "field": "Other Loan Status",
        "type": "yesno"
    },
    {
        "id": "q16",
        "question": "To discuss further details with you we want to connect our area sales manager so can you please suggest a suitable date for a meeting.",
        "field": "Meeting Date",
        "type": "text"
    },
    {
        "id": "q16a",
        "question": "What time would be convenient for you?",
        "field": "Meeting Time",
        "type": "text"
    },
    {
        "id": "q17",
        "question": "What is your CIBIL score?",
        "field": "CIBIL Score",
        "type": "numeric"
    },
    {
        "id": "q18",
        "question": "What is your current designation/job title?",
        "field": "Customer Designation",
        "type": "text"
    },
    # Co-Applicant Details (Questions-only, no extraction)
    {
        "id": "q19",
        "question": "What is the co-applicant's designation/job title?",
        "field": "Co-Applicant Designation",
        "type": "question_only"
    },
    {
        "id": "q20",
        "question": "What is the co-applicant's company name?",
        "field": "Co-Applicant Company",
        "type": "question_only"
    },
    {
        "id": "q21",
        "question": "What is the co-applicant's monthly salary?",
        "field": "Co-Applicant Salary",
        "type": "question_only"
    },
    {
        "id": "q22",
        "question": "What is the co-applicant's date of birth?",
        "field": "Co-Applicant DOB",
        "type": "question_only"
    },
    {
        "id": "q23",
        "question": "What is your relationship with the co-applicant?",
        "field": "Co-Applicant Relationship",
        "type": "question_only"
    },
    # Document Questions (Questions-only, no extraction)
    {
        "id": "q24",
        "question": "Do you have your Aadhar card, PAN card, last 3 months salary slips, last 6 months bank statement for verification, sale deed copy of the property?",
        "field": "Documents",
        "type": "question_only"
    }
]

def detect_out_of_box_response(customer_response: str) -> bool:
    """
    Detect if customer is giving an objection or out-of-box response
    Returns True if out-of-box, False otherwise
    """
    response_lower = customer_response.lower().strip()
    
    # Objection patterns
    objection_patterns = [
        "don't want to share", "dont want to share",
        "i don't want", "i dont want",
        "why should i", "why would i",
        "what's the benefit", "whats the benefit",
        "what will i get", "what do i get",
        "not interested in sharing",
        "that's personal", "thats personal",
        "too personal", "private information",
        "why do you need", "why you need",
        "roi", "return on investment", "percentage",
        "better offer", "competitive",
        "other banks", "comparison",
        "not comfortable", "uncomfortable", "not comforatble",  # Include typo variations
        "can't share", "cant share", "cannot share",
        "won't share", "wont share", "will not share",
        "not ready to share", "hesitant to share",
        "reluctant to", "reluctant",
        "privacy concern", "concerned about privacy"
    ]
    
    # Check if any objection pattern matches
    for pattern in objection_patterns:
        if pattern in response_lower:
            return True
    
    # Additional check: detect "share" + negative words (catches typos)
    if "share" in response_lower:
        negative_words = ["not", "no", "never", "cant", "can't", "wont", "won't", "dont", "don't", "unable", "cannot"]
        if any(neg in response_lower for neg in negative_words):
            return True
    
    # Check for ROI/benefit questions with question marks
    if ("roi" in response_lower or "percent" in response_lower or "why" in response_lower) and "?" in customer_response:
        return True
    
    return False

def handle_out_of_box_question(customer_response: str) -> str:
    """
    Handle out-of-box questions using LLM
    """
    try:
        prompt = f"""The customer asked an objection or question during a loan transfer conversation: "{customer_response}"

Please provide a professional, empathetic response that:
1. Addresses their concern
2. Provides value proposition if they're asking about benefits
3. Reassures them about privacy if they're concerned about sharing information
4. Keeps the response concise (2-3 sentences max)
5. Smoothly transitions back to the loan application process

Response:"""
        
        response = get_followup_question(prompt)
        return response.strip()
    except Exception as e:
        print(f" LLM error in out-of-box handling: {e}")
        return "I understand your concern. We ensure all your information is kept confidential and used solely for processing your loan transfer. This helps us provide you with the best possible offer. Shall we continue with the application?"

# def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
#     """
#     Suggest random questions from the remaining unanswered questions
#     Returns list of question dictionaries
#     """
#     # Define co-applicant sequence order
#     co_applicant_sequence = [
#         "Co-Applicant Company",
#         "Co-Applicant Designation",
#         "Co-Applicant Salary",
#         "Co-Applicant DOB",
#         "Co-Applicant Relationship"
#     ]
    
#     # Separate available questions into co-applicant and regular
#     available_regular = []
#     available_co_applicant = []
    
#     for q in QUESTION_BANK:
#         # Skip if already asked
#         if q["id"] in asked_questions:
#             continue
        
#         # Skip if field is already filled
#         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
#             continue
        
#         # Separate co-applicant questions
#         if q["field"].startswith("Co-Applicant"):
#             available_co_applicant.append(q)
#         else:
#             available_regular.append(q)
    
#     # Sort co-applicant questions by sequence
#     available_co_applicant.sort(key=lambda q: co_applicant_sequence.index(q["field"]) if q["field"] in co_applicant_sequence else 999)
    
#     # Build suggestion list
#     suggestions = []
    
#     # First, add next co-applicant question in sequence (if any available)
#     if available_co_applicant:
#         suggestions.append(available_co_applicant[0])  # Take the first one (next in sequence)
    
#     # Then fill remaining slots with random regular questions
#     remaining_slots = num_suggestions - len(suggestions)
#     if remaining_slots > 0 and available_regular:
#         if len(available_regular) <= remaining_slots:
#             suggestions.extend(available_regular)
#         else:
#             suggestions.extend(random.sample(available_regular, remaining_slots))
    
#     # If we still need more and have more co-applicant questions, add them in sequence
#     if len(suggestions) < num_suggestions and len(available_co_applicant) > 1:
#         remaining_slots = num_suggestions - len(suggestions)
#         suggestions.extend(available_co_applicant[1:1+remaining_slots])
    
#     return suggestions

# def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
#     """
#     Suggest random questions from the remaining unanswered questions
#     Returns list of question dictionaries
#     """
#     # Filter out already asked questions and questions that have been answered
#     available_questions = []
    
#     for q in QUESTION_BANK:
#         # Skip if already asked
#         if q["id"] in asked_questions:
#             continue
        
#         # Skip if field is already filled
#         if q["field"] in conversation_summary and conversation_summary[q["field"]].get("parsed") is not None:
#             continue
        
#         available_questions.append(q)
    
#     # If fewer questions available than requested, return all available
#     if len(available_questions) <= num_suggestions:
#         return available_questions
    
#     # Randomly select the requested number of questions
#     return random.sample(available_questions, num_suggestions)

QUESTION_GROUPS = [
    {
        "name": "Loan Details",
        "fields": ["Bank", "ROI", "Sanctioned Amount", "Outstanding"]
    },
    {
        "name": "Loan Details Other",
        "fields": ["EMI", "EMIs Paid", "CIBIL Score", "Tenure", "Other Loan Status"]
    },
    {
        "name": "Work Details",
        "fields": ["Company", "Customer Designation", "Salary"]
    },
    {
        "name": "Personal Details",
        "fields": ["Customer Name", "DOB"]
    },
    {
        "name": "Property Details",
        "fields": ["Property Value", "Pincode", "Property Type"]
    },
    {
        "name": "Co-Applicant Details",
        "fields": ["Co-Applicant Designation", "Co-Applicant Company", "Co-Applicant Salary", "Co-Applicant DOB", "Co-Applicant Relationship"]
    },
    {
        "name": "Meeting Details",
        "fields": ["Documents", "Meeting Date", "Meeting Time"]
    }
]

def get_current_group_index(asked_questions: set, conversation_summary: dict) -> int:
    """
    Determine which group should be the primary focus based on completion status
    Returns the index of the first group that has unanswered questions
    """
    for idx, group in enumerate(QUESTION_GROUPS):
        # Check if this group has any unanswered questions
        for q in QUESTION_BANK:
            if q["field"] in group["fields"]:
                # Check if not asked and not answered
                if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
                    return idx
    # All groups complete, return last group
    return len(QUESTION_GROUPS) - 1

def suggest_random_questions(asked_questions: set, conversation_summary: dict, num_suggestions: int = 3) -> list:
    """
    Suggest random questions using grouped logic:
    - Focus on current group
    - When 1-2 questions remain in current group, start mixing in next group questions
    Returns list of question dictionaries
    """
    # Get the current active group
    current_group_idx = get_current_group_index(asked_questions, conversation_summary)
    
    # Collect available questions from current group
    current_group_questions = []
    for q in QUESTION_BANK:
        if q["field"] in QUESTION_GROUPS[current_group_idx]["fields"]:
            # Skip if already asked or answered
            if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
                current_group_questions.append(q)
    
    # Initialize suggestions list
    suggestions = []
    
    # If current group has 3+ questions, randomly select 3 from it
    if len(current_group_questions) >= num_suggestions:
        suggestions = random.sample(current_group_questions, num_suggestions)
    
    # If current group has 1-2 questions, take them all and fill from next group
    elif len(current_group_questions) > 0:
        suggestions.extend(current_group_questions)
        remaining_slots = num_suggestions - len(current_group_questions)
        
        # Get questions from next group(s)
        next_group_idx = current_group_idx + 1
        while remaining_slots > 0 and next_group_idx < len(QUESTION_GROUPS):
            next_group_questions = []
            for q in QUESTION_BANK:
                if q["field"] in QUESTION_GROUPS[next_group_idx]["fields"]:
                    if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
                        next_group_questions.append(q)
            
            # Add questions from next group
            if next_group_questions:
                take_count = min(remaining_slots, len(next_group_questions))
                suggestions.extend(random.sample(next_group_questions, take_count))
                remaining_slots -= take_count
            
            next_group_idx += 1
    
    # If current group is empty, move to next group
    else:
        next_group_idx = current_group_idx + 1
        if next_group_idx < len(QUESTION_GROUPS):
            next_group_questions = []
            for q in QUESTION_BANK:
                if q["field"] in QUESTION_GROUPS[next_group_idx]["fields"]:
                    if q["id"] not in asked_questions and conversation_summary.get(q["field"], {}).get("parsed") is None:
                        next_group_questions.append(q)
            
            if next_group_questions:
                take_count = min(num_suggestions, len(next_group_questions))
                suggestions = random.sample(next_group_questions, take_count)
    
    return suggestions

def detect_asked_question(agent_question: str, question_bank: list = QUESTION_BANK) -> dict:
    """
    Detect which question from the bank was asked by the agent
    Returns the question dictionary or None
    Uses improved fuzzy matching with field-specific keywords
    """
    agent_q_lower = agent_question.lower().strip()
    # Remove punctuation for better word matching
    agent_q_clean = re.sub(r'[^\w\s]', ' ', agent_q_lower)
    
    # Define field-specific keywords for better matching
    # IMPORTANT: Order matters - check more specific fields first!
    # Co-Applicant fields should be checked BEFORE customer fields
    field_keywords = {
        "Bank": ["bank", "bank name"],
        "EMI": ["monthly emi", "current emi", "emi amount", "emi"],
        "EMIs Paid": ["emis", "paid", "installments"],
        "Sanctioned Amount": ["sanctioned", "sanction", "loan amount"],
        "Outstanding": ["outstanding", "balance amount", "remaining"],
        "Tenure": ["loan tenure", "loan period"],  # Only loan-specific keywords
        "ROI": ["roi", "interest", "rate", "rate of interest", "interest rate"],
        "Pincode": ["pincode", "pin code", "pin", "postal code"],
        "Property Type": ["property type", "apartment", "villa", "house"],
        "Property Value": ["property value", "market value"],
        "Customer Name": ["your name", "full name"],
        "DOB": ["your date of birth", "your dob", "birth"],
        "Company": ["your company", "employer", "organization"],
        "Salary": ["your salary", "salary", "income"],
        "Other Loan Status": ["other loan", "existing loan", "ongoing loan", "obligation"],
        "Meeting Date": ["meeting date", "appointment date", "suitable date", "schedule a meeting"],
        "Meeting Time": ["meeting time", "convenient time", "schedule time"],
        "CIBIL Score": ["cibil", "credit score"],
        "Customer Designation": ["your designation", "your job", "your current designation"],
        # Co-Applicant fields (specific keywords for each field)
        "Co-Applicant Designation": ["co-applicant's designation", "co-applicant designation", "co applicant designation", "co-applicant's job"],
        "Co-Applicant Company": ["co-applicant's company", "co-applicant company", "co applicant company"],
        "Co-Applicant Salary": ["co-applicant's salary", "co-applicant salary", "co applicant salary", "co-applicant's monthly salary", "co-applicant monthly salary", "co applicant monthly salary"],
        "Co-Applicant DOB": ["co-applicant's dob", "co-applicant dob", "co applicant dob", "co-applicant's date of birth"],
        "Co-Applicant Relationship": ["relationship", "co-applicant relationship"],
        # Document fields (specific keywords)
        "Documents": ["aadhar card", "aadhaar card", "aadhar", "aadhaar", "pan card", "salary slip", "payslip", "pay slip", "bank statement", "sale deed", "deed copy", "documents", "document"]
    }
    
    # PRIORITY CHECK: If "co-applicant" or "co applicant" is in the question, ONLY match Co-Applicant fields
    is_co_applicant_question = "co-applicant" in agent_q_lower or "co applicant" in agent_q_lower
    
    # PRIORITY CHECK: If document-related keywords, check for specific document type
    is_document_question = any(word in agent_q_lower for word in ["provide", "document", "verification", "card", "slip", "statement", "deed"])
    
    # Try exact or close match
    for q in question_bank:
        q_lower = q["question"].lower()
        field_name = q["field"]
        
        # Skip non-co-applicant fields if this is a co-applicant question
        if is_co_applicant_question and not field_name.startswith("Co-Applicant"):
            continue
        
        # Skip co-applicant fields if this is NOT a co-applicant question
        if not is_co_applicant_question and field_name.startswith("Co-Applicant"):
            continue
        
        # Exact match
        if agent_q_lower == q_lower:
            return q
        
        # Check for field-specific keywords first
        if field_name in field_keywords:
            for keyword in field_keywords[field_name]:
                if keyword in agent_q_lower:
                    # Found a field-specific keyword - likely a match!
                    # Do basic word overlap check to confirm (use cleaned version)
                    agent_words = set(agent_q_clean.split())
                    q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
                    q_words = set(q_clean.split())
                    common_words = {"is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", "do", "are", "have", "for", "can", "please", "tell", "me", "my"}
                    agent_words -= common_words
                    q_words -= common_words
                    
                    # If any significant words overlap, it's a match
                    if len(agent_words & q_words) > 0:
                        return q
        
        # Fallback: Partial match with lower threshold (40% instead of 60%)
        # SKIP fallback for co-applicant and document questions to prevent false matches
        if not is_co_applicant_question and not is_document_question:
            agent_words = set(agent_q_clean.split())
            q_clean = re.sub(r'[^\w\s]', ' ', q_lower)
            q_words = set(q_clean.split())
            
            # Remove common words
            common_words = {
                "is", "the", "a", "an", "what", "your", "how", "of", "you", "to", "in", 
                "do", "are", "have", "for", "can", "please", "tell", "me", "my",
                "would", "be", "will", "when", "where", "should", "could",
                "name", "date", "current", "amount", "value", "balance", "loan" 
            }
            agent_words -= common_words
            q_words -= common_words
            
            if len(q_words) > 0:
                overlap = len(agent_words & q_words) / len(q_words)
                if overlap >= 0.6:  
                    return q
    
    return None

def extract_field_from_response(question_obj: dict, customer_response: str, conversation_summary: dict) -> tuple:
    """
    Extract the field value from customer response based on the question asked
    Returns (success: bool, value: any)
    """
    field_name = question_obj["field"]
    field_type = question_obj["type"]
    
    response_lower = customer_response.lower().strip()
    
    # Check for skip/don't know
    skip_keywords = ["don't know", "dont know", "don't remember", "dont remember", 
                     "forgot", "not sure", "idk", "no idea"]
    if any(kw in response_lower for kw in skip_keywords):
        return True, "N/A"
    
    # Use existing detection functions
    detected = detect_multiple_answers(customer_response, conversation_summary, current_fields={field_name})
    
    if field_name in detected:
        return True, detected[field_name]
    
    # Fallback: Try to extract based on field type
    if field_type == "numeric":
        # Determine numeric type
        numeric_type = "money"
        if field_name in ["Tenure", "EMIs Paid"]:
            numeric_type = "plain"
        elif field_name == "ROI":
            numeric_type = "roi"
        
        num = extract_number_from_text(customer_response, numeric_type)
        if num is not None and num > 0:
            return True, num
    
    elif field_type == "text":
        if field_name == "Bank":
            bank_name = customer_response.strip().upper()
            if len(bank_name) > 1:
                return True, bank_name
        
        elif field_name == "Customer Name":
            validated = validate_full_name(customer_response, silent=True)
            if validated:
                return True, validated
        
        elif field_name == "DOB":
            validated = validate_dob(customer_response, silent=True)
            if validated:
                return True, validated
        
        elif field_name == "Pincode":
            m = re.search(r"\b(\d{6})\b", customer_response)
            if m and validate_pincode(m.group(1)):
                return True, m.group(1)
        
        elif field_name == "Property Type":
            m = re.search(r"\b(apartment|villa|independent\s*house|flat|house|residential|commercial)\b", 
                         customer_response, re.IGNORECASE)
            if m:
                return True, m.group(1).title()
        
        elif field_name == "Company":
            company_name = customer_response.strip().title()
            if len(company_name) >= 2:
                return True, company_name
    
    elif field_type == "yesno":
        if re.search(r"\b(yes|yep|yeah|ya)\b", response_lower):
            return True, "yes"
        elif re.search(r"\b(no|nah|nope)\b", response_lower):
            return True, "no"
    
    elif field_type == "appointment":
        try:
            cleaned_input = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', customer_response, flags=re.IGNORECASE)
            dt = parser.parse(cleaned_input, fuzzy=True, dayfirst=False)
            now = datetime.now()
            
            if 'tomorrow' in response_lower and dt.date() == now.date():
                dt = dt + timedelta(days=1)
            
            if dt <= now + timedelta(minutes=5):
                return False, None
            
            appt = dt.strftime("%d-%m-%Y %I:%M %p")
            return True, appt
        except:
            # Accept raw input if it looks like a date/time
            if any(word in response_lower for word in ["monday", "tuesday", "tomorrow", "next", "am", "pm"]):
                return True, customer_response.strip().title()
    
    return False, None

def chatbot_question_suggestion_flow():
    """
    New chatbot flow with question suggestions
    """
    conversation_summary = {}
    asked_questions = set()  # Track which questions have been asked
    
    print("Agent: Hello! I'm calling from ABC Housing Finance. We help customers transfer their existing home loans to get better rates and terms.")
    print()
    
    try:
        # Initialize all fields in conversation summary
        for q in QUESTION_BANK:
            if q["field"] not in conversation_summary:
                conversation_summary[q["field"]] = {"raw": None, "parsed": None}
        
        while True:
            # Check if all questions are answered
            unanswered = [q for q in QUESTION_BANK 
                         if q["id"] not in asked_questions 
                         and conversation_summary[q["field"]].get("parsed") is None]
            
            if not unanswered:
                print("\n All questions have been answered!")
                break
            
            # Suggest 3 random questions
            suggestions = suggest_random_questions(asked_questions, conversation_summary, num_suggestions=3)
            
            if not suggestions:
                break
            
            print("\n" + "="*60)
            print(" SUGGESTED QUESTIONS FOR AGENT:")
            for idx, q in enumerate(suggestions, 1):
                print(f"   {idx}. {q['question']}")
            print("="*60)
            print()
            
            # Get input: Agent's question + Customer's response
            print("Please enter the question the agent asked followed by the customer's response:")
            print("Format: [Agent's Question?] [Customer's Response]")
            print("        OR [Agent's Question] | [Customer's Response]")
            print("(Or type 'exit' to quit)")
            print()
            
            user_input = input("Input: ").strip()
            
            if user_input.lower() in ["exit", "quit", "stop"]:
                print("\nAgent: Thank you for your time. Have a great day!")
                raise SystemExit()
            
            # Parse the input - support two formats:
            # 1. "Question? Answer" (preferred)
            # 2. "Question | Answer" (alternative)
            agent_question = None
            customer_response = None
            
            if "?" in user_input:
                # Split on the first question mark
                parts = user_input.split("?", 1)
                if len(parts) == 2:
                    agent_question = (parts[0] + "?").strip()
                    customer_response = parts[1].strip()
            elif "|" in user_input:
                # Fall back to pipe separator
                parts = user_input.split("|", 1)
                agent_question = parts[0].strip()
                customer_response = parts[1].strip()
            
            if not agent_question or not customer_response:
                print("⚠️ Invalid format. Please use one of:")
                print("   • Question? Answer")
                print("   • Question | Answer")
                continue
            
            # Check for out-of-box response
            if detect_out_of_box_response(customer_response):
                print("\n Detected out-of-box response/objection...")
                oob_response = handle_out_of_box_question(customer_response)
                print(f"\nAgent: {oob_response}")
                print()
                # Don't mark question as done, allow re-asking
                continue
            
            # Detect which question was asked (search ALL questions, not just suggestions)
            asked_q_obj = detect_asked_question(agent_question, QUESTION_BANK)
            
            if not asked_q_obj:
                print("⚠️ Could not identify the question asked.")
                print("   Tip: Try to use keywords from the question or rephrase it.")
                continue
            
            # Mark question as asked
            asked_questions.add(asked_q_obj["id"])
            
            # Extract answer from customer response
            success, value = extract_field_from_response(asked_q_obj, customer_response, conversation_summary)
            
            if success:
                field_name = asked_q_obj["field"]
                conversation_summary[field_name] = {
                    "raw": customer_response,
                    "parsed": value
                }
                
                # Acknowledge
                if value == "N/A":
                    print(f"\n✓ Noted: {field_name} - Not Available")
                elif isinstance(value, (int, float)):
                    if field_name in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
                        words = format_money_in_words(value)
                        print(f"\n✓ Understood: {field_name} as {words}")
                    elif field_name == "ROI":
                        print(f"\n✓ Understood: Interest Rate as {value}%")
                    else:
                        print(f"\n✓ Understood: {field_name} as {value}")
                else:
                    print(f"\n✓ Understood: {field_name} as {value}")
                
                # Show all extracted fields so far (one below the other)
                print("\n" + "-"*60)
                print("📝 EXTRACTED FIELDS SO FAR:")
                print("-"*60)
                for key, val_dict in conversation_summary.items():
                    parsed_val = val_dict.get("parsed")
                    if parsed_val is not None and parsed_val != "N/A":
                        if isinstance(parsed_val, (int, float)):
                            if key in ["EMI", "Sanctioned Amount", "Outstanding", "Salary", "Property Value", "Other Loan EMI", "Additional Income"]:
                                print(f"   • {key}: ₹{parsed_val:,.0f}")
                            elif key == "ROI":
                                print(f"   • {key}: {parsed_val}%")
                            else:
                                print(f"   • {key}: {parsed_val}")
                        else:
                            print(f"   • {key}: {parsed_val}")
                print("-"*60)
                
                # Show progress
                total_questions = len(QUESTION_BANK)
                answered = len(asked_questions)
                print(f"\n📊 Progress: {answered}/{total_questions} questions answered")
            else:
                print(f"\n Could not extract valid answer for {asked_q_obj['field']}. Please try again.")
                # Remove from asked questions so it can be suggested again
                asked_questions.discard(asked_q_obj["id"])
        
        # Final Summary
        print("\n" + "="*60)
        print(" CONVERSATION SUMMARY")
        print("="*60)
        for key, value in conversation_summary.items():
            parsed_value = value.get("parsed") if isinstance(value, dict) else value
            if parsed_value is not None:
                print(f"{key}: {parsed_value}")
        print("="*60)
        
        print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
        print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
        print("\nAgent: Thank you for your time. Have a great day ahead!")
    
    except SystemExit:
        return

# ---------------------
# Main conversation flow
# ---------------------
def chatbot_uploaded_flow():
    conversation_summary = {}
    try:
        interested = {
            "Interested": {"type": "yesno"}
        }
        ask_multi_fields(
            "Hello! I'm calling from ABC Housing Finance. Are you exploring a new home loan, or are you looking to transfer your existing home loan?",
            interested,
            conversation_summary
        )

        # A) Bank + EMI + EMIs Paid
        bank_loan_fields = {
            "Bank": {"type": "text", "text_field": "bank"},
            "EMI": {"type": "numeric", "numeric_type": "money"},
            "EMIs Paid": {"type": "numeric", "numeric_type": "plain"}
        }
        ask_multi_fields(
            "Could you please share the Bank Name where your current loan is, your EMI Amount, and roughly how many EMIs you've already paid?",
            bank_loan_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # B) Sanctioned Amount + Outstanding
        sanctioned_fields = {
            "Sanctioned Amount": {"type": "numeric", "numeric_type": "money"},
            "Outstanding": {"type": "numeric", "numeric_type": "money"}
        }
        ask_multi_fields(
            "Do you remember your Sanctioned Amount and your Current Outstanding Balance?",
            sanctioned_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # C) Tenure + ROI
        tenure_fields = {
            "Tenure": {"type": "numeric", "numeric_type": "plain"},
            "ROI": {"type": "numeric", "numeric_type": "roi"}
        }
        ask_multi_fields(
            "What's the Loan Tenure you've opted for (in years) and your Current Rate of Interest?",
            tenure_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # D) Pincode + Property Type + Property Value
        property_fields = {
            "Pincode": {"type": "text", "text_field": "pincode"},
            "Property Type": {"type": "text"},
            "Property Value": {"type": "numeric", "numeric_type": "money"}
        }
        ask_multi_fields(
            "Can you please tell me your property's PIN code, the type of property (like an apartment, villa, or independent house), and the approximate market value?",
            property_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # E) Name + DOB
        personal_fields = {
            "Customer Name": {"type": "text", "text_field": "name"},
            "DOB": {"type": "validator", "validator": validate_dob}
        }
        ask_multi_fields(
            "May I have your Full Name and Date of Birth?",
            personal_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # F) Employer
        emp_fields = {
            "Company": {"type": "text"}
        }
        ask_multi_fields(
            "Could you tell me your company's name?",
            emp_fields,
            conversation_summary,
            optional_subfields=set() 
        )

        # G) Salary
        income_fields = {
            "Salary": {"type": "numeric", "numeric_type": "money"}
        }
        ask_multi_fields(
            "What is your monthly salary?",
            income_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # H) Other Loan Status
        other_status_fields = {
            "Other Loan Status": {"type": "yesno"}
        }
        ask_multi_fields(
            "Do you currently have any Other Ongoing Loans (yes/no)?",
            other_status_fields,
            conversation_summary,
            optional_subfields=set()
        )
        
        # I) Appointment
        appointment_fields = {"Appointment": {"type": "appointment"}}
        ask_multi_fields(
            "Finally, can you suggest a suitable Date and Time for a meeting with our Sales Manager?",
            appointment_fields,
            conversation_summary,
            optional_subfields=set()
        )

        # Final Summary
        print("\nAgent: Thank you for sharing all these details. Our loan expert will review your profile and connect with you shortly with the best available offer.")
        print("Agent: Please submit the following documents in the office for completion of the process: Aadhar card, Sale deed, Last 3 months salary slip, 6 months bank statement.")
        print("\n--- Conversation Summary ---")
        for key, value in conversation_summary.items():
            parsed_value = value.get("parsed") if isinstance(value, dict) else value
            print(f"{key}: {parsed_value}")

        print("\nAgent: Thank you for your time. Have a great day ahead!")

    except SystemExit:
        return

if __name__ == "__main__":
    # Use the new question-based suggestion flow
    chatbot_question_suggestion_flow()
    
    # To use the old flow instead, uncomment the line below:
    # chatbot_uploaded_flow()

