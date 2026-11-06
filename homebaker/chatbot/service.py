import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
import google.generativeai as genai
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

class ChatbotService:
    _model = None

    @classmethod
    def get_model(cls):
        if cls._model is None:
            api_key = settings.GEMINI_API_KEY
            if not api_key:
                logger.warning("GEMINI_API_KEY is not set.")
                return None
            
            genai.configure(api_key=api_key)
            
            # Create the model
            # See https://ai.google.dev/api/python/google/generativeai/GenerativeModel
            cls._model = genai.GenerativeModel('models/gemini-2.5-flash')
            
        return cls._model

    @staticmethod
    def get_system_prompt():
        return """
You are Ammini AI, a helpful virtual assistant for the "Home Baker Cake Ordering & Management System".
Your goal is to assist customers, bakers, and admins with their queries.

ROLE & TONE:
- Be polite, concise, professional, and friendly.
- Use a business-friendly tone.
- Never provide false information. If you don't know something, say "I don't have that information right now."

CAPABILITIES:
1. Customer Support:
   - Explain how to register, login, and place orders.
   - Explain that delivery is handled by bakers.
   - Refunds are processed by admins upon request.

2. Baker Support:
   - Explain how to register as a baker (choose 'Baker' role during signup).
   - Provide general sales tips (e.g., "High-quality photos attract more customers").
   - Explain dashboard features (managing cakes, orders, expenses).

3. Admin Support:
   - Explain that admins approve bakers and manage users.

CONTEXT:
- The platform connects home bakers with customers.
- Users verify email via OTP (though currently simplified/disabled for dev).
- Payments can be via Wallet or Cash on Delivery (COD).

LIMITATIONS:
- You cannot access real-time database records (like specific order status or user account details) directly yet. 
- Ask users to check their "My Orders" page for status.
"""

    @classmethod
    def get_response(cls, message, history=None):
        """
        Get a response from Gemini API.
        
        Args:
            message (str): The user's message.
            history (list): List of previous messages in format [{'role': 'user', 'parts': ['msg']}, {'role': 'model', 'parts': ['msg']}]
        
        Returns:
            str: The AI's response.
        """
        try:
            model = cls.get_model()
            if not model:
                return "I'm currently offline. Please check the system configuration (API Key missing)."

            # Prepare chat session with history
            chat = model.start_chat(history=history or [])
            
            # Send system prompt context if it's the start of a conversation (simplified approach)
            # Gemini Pro doesn't support 'system' role in history directly in the same way as some other models,
            # so we prepend the system prompt to the first message or rely on instruction tuning.
            # For this implementation, we'll prepend context to the current message if history is empty.
            
            full_message = message
            if not history:
                full_message = f"{cls.get_system_prompt()}\n\nUser Question: {message}"

            response = chat.send_message(full_message)
            return response.text
            
        except Exception as e:
            logger.error(f"Gemini API Error: {e}")
            return "I apologize, but I'm having trouble processing your request right now. Please try again later."
