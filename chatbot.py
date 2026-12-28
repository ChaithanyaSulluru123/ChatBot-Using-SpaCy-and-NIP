import spacy
import random
import re
from spacy.matcher import PhraseMatcher
from datetime import datetime, date, timedelta


nlp = spacy.load("en_core_web_sm")

intents = {
    "GREETING": [
        "hello", "hi", "hey",
        "good morning", "good afternoon", "good evening"
    ],
    "GOODBYE": [
        "bye", "goodbye", "see you", "see you later"
    ],
    "THANKS": [
        "thanks", "thank you"
    ],
    "BOT_IDENTITY": [
        "who are you", "what are you",
        "are you a bot", "are you a chatbot"
    ],
    "INTRODUCTION": [
        "my name is", "call me"
    ],
    "HELP": [
        "help", "what can you do", "how can you help me"
        ],
    "SERVICES": [
        "services", "what services do you provide",
        "what do you offer"
    ],
    "HOURS": [
        "working hours", "business hours",
        "when are you open", "opening time"
    ],
    "CONTACT": [
        "contact", "contact details",
        "phone number", "email address"
    ],
    "BOOKING": [
        "book", "booking", "appointment",
        "schedule an appointment", "make a reservation"
    ],
    "PRICING": [
        "price", "pricing", "cost", "how much"
    ]
}


responses = {
    "GREETING": [
        "Hello! How can I help you?",
        "Hi! Nice to meet you.",
        "Hey! What can I do for you?"
    ],
    "GOODBYE": [
        "Goodbye! Have a nice day.",
        "See you later!",
        "Bye! Take care."
    ],
    "THANKS": ["You're welcome!", "Happy to help!"],
    "BOT_IDENTITY": [
        "I am a chatbot developed using Python and spaCy.",
        "I am an NLP chatbot designed to understand your queries."
    ],
    "HELP": [
        "I can help you with greetings, services, bookings, pricing and contact information."
    ],
    "SERVICES": ["I can provide information about available services."],
    "HOURS": ["Our working hours are 9 AM to 6 PM, Monday to Saturday."],
    "CONTACT": ["You can contact our support team through email or phone."],
    "PRICING": ["Please contact our support team for pricing details."]
}


fallback_responses = [
    "I'm not sure I understand. Could you explain it differently?",
    "Sorry, I didn't understand your question.",
    "Could you please provide more details?"
]


booking_details = {
    "PERSON": None,
    "MOBILE": None,
    "DATE": None,
    "TIME": None,
    "LOCATION": None
}

waiting_for = None


# Indian mobile number: 10 digits starting with 6-9, with an optional
# +91, 91 or 0 prefix. Spaces and hyphens are allowed.
MOBILE_PATTERN = (
    r"(?:(?:\+?91|0)[ -]?)?"
    r"[6-9]\d{2}[ -]?\d{2}[ -]?\d[ -]?\d{4}"
)


def validate_name(name):
    return 2 <= len(name) <= 50 and bool(
        re.fullmatch(r"[A-Za-z]+(?:[ '-][A-Za-z]+)*", name)
    )


def validate_mobile(user_input):
    value = user_input.strip()

    if not re.fullmatch(MOBILE_PATTERN, value):
        return None

    digits = re.sub(r"\D", "", value)
    return f"+91 {digits[-10:]}"


def extract_mobile(text):
    """Find a mobile number inside a longer sentence."""
    match = re.search(rf"(?<![\w+]){MOBILE_PATTERN}(?!\w)", text)
    return validate_mobile(match.group()) if match else None


def extract_entities(text):
    doc = nlp(text)

    entities = {
        label: [ent.text for ent in doc.ents if ent.label_ == label]
        for label in ("PERSON", "GPE")
    }

   
    match = re.search(
        r"\b(my name is|call me|i am|i'm|this is)\s+"
        r"([A-Za-z]+(?:[ '-][A-Za-z]+)*)",
        text,
        re.IGNORECASE
    )

    if match:
        name = match.group(2)
        clear = match.group(1).lower() in ("my name is", "call me")
        proper = all(
            token.pos_ == "PROPN"
            for token in doc
            if match.start(2) <= token.idx < match.end(2)
        )

        if (clear or proper) and validate_name(name):
            entities["PERSON"] = [name.title()]

    return entities


lemma_matcher = PhraseMatcher(nlp.vocab, attr="LEMMA")
exact_matcher = PhraseMatcher(nlp.vocab, attr="LOWER")

for intent_name, patterns in intents.items():
    lemma_matcher.add(intent_name, [nlp(p) for p in patterns])
    exact_matcher.add(intent_name, [nlp.make_doc(p) for p in patterns])


def identify_intent(text):
    doc = nlp(text.lower())
    matches = list(lemma_matcher(doc)) + list(exact_matcher(doc))
    found = {nlp.vocab.strings[i]: end - start for i, start, end in matches}

    if not found:
        return "UNKNOWN"

    if "BOOKING" in found and extract_mobile(text):
        return "BOOKING"

    weak = {"GREETING", "INTRODUCTION", "THANKS"}
    return max(found, key=lambda k: (k not in weak, found[k]))


def validate_date(user_input):
    value = user_input.lower()
    today = date.today()

    relative = {
        "today": 0,
        "tomorrow": 1,
        "day after tomorrow": 2
    }

    if value in relative:
        return today + timedelta(days=relative[value])

    for date_format in [
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%m-%y",
        "%d/%m/%y"
    ]:
        try:
            parsed_date = datetime.strptime(user_input, date_format).date()
        except ValueError:
            continue

        return parsed_date if parsed_date >= today else None

    return None


def pick_date():
    """Open a calendar window and return the chosen date as DD-MM-YYYY.

    Returns None if the window is closed or a calendar cannot be shown,
    so that the user can type the date instead.
    """
    try:
        import tkinter as tk
        from tkcalendar import Calendar

        root = tk.Tk()
    except Exception:  # package missing or no display available
        return None

    root.title("Select booking date")
    root.attributes("-topmost", True)
    selected = None

    calendar = Calendar(
        root,
        selectmode="day",
        mindate=date.today(),  # past dates cannot be picked
        date_pattern="dd-mm-yyyy"
    )
    calendar.pack(padx=20, pady=10)

    def confirm():
        nonlocal selected
        selected = calendar.get_date()
        root.destroy()

    tk.Button(root, text="Select", command=confirm).pack(pady=(0, 10))
    root.mainloop()

    return selected


def validate_time(user_input):
    value = user_input.upper()

    # 12-hour format
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)", value)

    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)

        if not 1 <= hour <= 12:
            return None

        hour_24 = hour % 12 + (12 if match.group(3) == "PM" else 0)

        return f"{hour_24:02d}:{minute:02d}"

    # 24-hour format
    match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", value)

    if match:
        return f"{int(match.group(1)):02d}:{match.group(2)}"

    return None


def validate_location(location):
    return 2 <= len(location) <= 80 and bool(
        re.fullmatch(r"[A-Za-z][A-Za-z ,'-]*", location)
    )


def reset_booking():
    global waiting_for

    for key in booking_details:
        booking_details[key] = None

    waiting_for = None


def booking_summary():
    return (
        f"Name: {booking_details['PERSON']}\n"
        f"Mobile: {booking_details['MOBILE']}\n"
        f"Date: {booking_details['DATE']}\n"
        f"Time: {booking_details['TIME']}\n"
        f"Location: {booking_details['LOCATION']}\n\n"
    )


def prefill_booking(text, entities):
    """Save details already present in the booking request."""
    if entities["PERSON"]:
        booking_details["PERSON"] = entities["PERSON"][0]

    booking_details["MOBILE"] = extract_mobile(text)

    if entities["GPE"]:
        booking_details["LOCATION"] = entities["GPE"][0].title()

    for ent in nlp(text).ents:
        if ent.label_ == "DATE":
            parsed_date = validate_date(ent.text)
            if parsed_date:
                booking_details["DATE"] = parsed_date.strftime("%d-%m-%Y")
        elif ent.label_ == "TIME":
            parsed_time = validate_time(ent.text)
            if parsed_time:
                booking_details["TIME"] = parsed_time


def handle_booking():
    global waiting_for

    prompts = {
        "PERSON": "May I know your name?",
        "MOBILE": "What is your mobile number? (Example: 9876543210 or +91 98765 43210)",
        "DATE": "Which date would you like to book? (Example: Tomorrow or 29-12-2026)",
        "TIME": "What time would you prefer? (Example: 5 PM or 17:00)",
        "LOCATION": "Which city or location would you prefer?"
    }

    for field, value in booking_details.items():
        if value is None:
            waiting_for = field
            return prompts[field]

    waiting_for = "CONFIRM"

    return (
        "\nPlease confirm your booking details:\n"
        + booking_summary()
        + "Would you like to confirm this booking? (Yes/No)"
    )


def process_booking_answer(user_input, entities):
    if waiting_for == "PERSON":
        name = entities["PERSON"][0] if entities["PERSON"] else user_input

        if not validate_name(name):
            return "Please enter a valid name using letters only."

        booking_details["PERSON"] = name.title()

    elif waiting_for == "MOBILE":
        # Accepts both "9876543210" and "my number is 9876543210"
        mobile = extract_mobile(user_input)

        if mobile is None:
            return (
                "Invalid mobile number. Please enter a 10-digit number "
                "starting with 6, 7, 8 or 9."
            )

        booking_details["MOBILE"] = mobile

    elif waiting_for == "DATE":
        parsed_date = validate_date(user_input)

        if parsed_date is None:
            return (
                "Invalid date or past date. "
                "Please enter a valid date, such as Tomorrow."
            )

        booking_details["DATE"] = parsed_date.strftime("%d-%m-%Y")

    elif waiting_for == "TIME":
        parsed_time = validate_time(user_input)

        if parsed_time is None:
            return (
                "Invalid time. Please enter a time such as "
                "5 PM, 10:30 AM or 17:00."
            )

        booking_details["TIME"] = parsed_time

    elif waiting_for == "LOCATION":
        location = entities["GPE"][0] if entities["GPE"] else user_input

        if not validate_location(location):
            return "Please enter a valid city or location."

        booking_details["LOCATION"] = location.title()

    elif waiting_for == "CONFIRM":
        answer = user_input.lower()

        if answer in ["yes", "y", "confirm"]:
            confirmation = (
                "\nBooking details confirmed!\n"
                + booking_summary()
                + "Thank you! Your booking details have been confirmed."
            )
            reset_booking()
            return confirmation

        if answer in ["no", "n", "cancel"]:
            reset_booking()
            return "Your booking has been cancelled."

        return "Please answer Yes or No."

    return handle_booking()


def generate_response(intent, entities):
    if intent == "INTRODUCTION":
        if entities["PERSON"]:
            return f"Hello {entities['PERSON'][0]}! Nice to meet you."

        return "Nice to meet you! May I know your name?"

    return random.choice(responses.get(intent, fallback_responses))


def chatbot():
    print("\n====================================")
    print("       SPACY NLP CHATBOT")
    print("====================================")
    print("Type 'exit' to stop the chatbot.")
    print("Type 'cancel booking' to cancel an ongoing booking.\n")

    while True:
        chosen_date = pick_date() if waiting_for == "DATE" else None

        if chosen_date:
            user_input = chosen_date
            print("You:", user_input)
        else:
            user_input = input("You: ").strip()

        command = user_input.lower()

        if command in ["exit", "quit", "stop"]:
            print("\nChatbot: Goodbye! Have a nice day.")
            break

        if not user_input:
            print("Chatbot: Please enter a message.\n")
            continue

        if waiting_for and command in ["cancel booking", "stop booking"]:
            reset_booking()
            print("\nChatbot: Your booking has been cancelled.\n")
            continue

        entities = extract_entities(user_input)

        if waiting_for:
            response = process_booking_answer(user_input, entities)
        else:
            intent = identify_intent(user_input)

            if intent == "UNKNOWN" and entities["PERSON"]:
                intent = "INTRODUCTION"

            if intent == "BOOKING":
                reset_booking()
                prefill_booking(user_input, entities)
                response = handle_booking()
            else:
                response = generate_response(intent, entities)

        print("\nChatbot:", response)


if __name__ == "__main__":
    chatbot()