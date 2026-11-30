Task 5: AI-Powered Bakery Order Management Agent
Task Description
Developed an AI-powered order management assistant for Sweet Crumbs Home Bakery using LangChain and Groq. The assistant interacts with customers through natural language, answers bakery-related questions, collects order details, creates new orders, and updates existing orders.

The system integrates Google Sheets to store and manage customer orders while enforcing business rules such as valid pickup dates, minimum advance notice, and quantity validation.

Implementation
LLM Integration: Integrated Groq's openai/gpt-oss-20b model using LangChain's ChatGroq.
AI Agent: Created a tool-calling agent using LangChain's create_agent to handle customer interactions and execute bakery operations.
Price Management: Implemented a tool to retrieve menu prices and calculate order totals.
Opening Hours: Implemented a tool to provide bakery opening hours based on the requested weekday.
Order Validation: Used Pydantic models to validate customer details, menu items, quantities, and pickup dates. Rejected invalid dates that do not satisfy the 24-hour advance-notice policy.
Google Sheets Integration: Connected Google Sheets using gspread and Google service account authentication to persist customer orders.
Order Creation: Implemented an order-logging tool that generates a unique Order ID and saves confirmed orders to Google Sheets.
Order Retrieval: Implemented an order-search tool to identify existing orders using customer details and pickup dates.
Order Modification: Implemented a quantity-update tool that modifies the existing spreadsheet row and recalculates the total instead of creating duplicate records.
Conversation Memory: Maintained conversation history, including AI responses and tool interactions, to support contextual conversations.
Prompt Engineering: Designed system instructions to guide the agent in collecting required details, requesting customer confirmation, selecting appropriate tools, and following bakery business rules.
Technologies Used
Python
LangChain
Groq API
GPT-OSS-20B
Pydantic
Google Sheets API
Google Service Account
gspread
python-dotenv
