"""
Train and persist two Scikit-learn NLP classification models for SmartCampus:
1. Department Classification Model -> models/department_model.joblib
2. Complaint Urgency Classification Model -> models/urgency_model.joblib

Supports English, Kannada, and Hindi complaints using a combined word + char_wb
TF-IDF FeatureUnion pipeline with LogisticRegression.
"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "models"
DEPARTMENT_MODEL_PATH = MODELS_DIR / "department_model.joblib"
URGENCY_MODEL_PATH = MODELS_DIR / "urgency_model.joblib"

# (text, department, urgency)
TRAINING_DATA = [
    # --- ACADEMICS ---
    ("Classroom projector is not working in Room 204", "Academics", "Medium"),
    ("Projector and smart board are broken in lecture hall", "Academics", "Medium"),
    ("Teacher is not taking classes regularly", "Academics", "High"),
    ("Professor has been absent for two weeks without substitute", "Academics", "High"),
    ("Faculty is skipping syllabus topics before exams", "Academics", "High"),
    ("Course syllabus has not been completed yet", "Academics", "High"),
    ("Lab computers are outdated and software keeps crashing", "Academics", "Medium"),
    ("Physics laboratory equipment is damaged and unavailable", "Academics", "Medium"),
    ("Computer lab internet is down during practical sessions", "Academics", "Medium"),
    ("Attendance percentage was marked wrongly by faculty", "Academics", "High"),
    ("I attended all lectures but my attendance shows short", "Academics", "High"),
    ("Classroom fan and air conditioning are not working", "Academics", "Low"),
    ("Desks and benches in classroom 302 are broken", "Academics", "Low"),
    ("No microphone in seminar hall so lectures are inaudible", "Academics", "Low"),
    ("Need extra tutorial classes for engineering mathematics", "Academics", "Low"),
    ("Timetable has clashing lecture hours for two core subjects", "Academics", "Medium"),
    ("Internal assignment deadlines are too cramped", "Academics", "Low"),
    ("Lecture notes and PPT slides are not uploaded on portal", "Academics", "Low"),
    ("Substitute faculty needed for data structures course", "Academics", "Medium"),
    ("Harassment or unfair grading behavior by course instructor", "Academics", "High"),
    ("Whiteboard markers are always missing in classroom", "Academics", "Low"),
    ("Faculty mentor is not responding to project guidance emails", "Academics", "Medium"),
    ("Capstone project guide has not been assigned yet", "Academics", "Medium"),
    ("Chemistry lab lacks basic reagents and safety goggles", "Academics", "High"),
    ("Classroom ceiling light is flickering during class", "Academics", "Low"),
    # Hindi - Academics
    ("कक्षा का प्रोजेक्टर काम नहीं कर रहा है", "Academics", "Medium"),
    ("शिक्षक नियमित रूप से कक्षाएं नहीं ले रहे हैं", "Academics", "High"),
    ("मेरी उपस्थिति गलत दर्ज की गई है", "Academics", "High"),
    ("सिलेबस अभी तक पूरा नहीं हुआ है", "Academics", "High"),
    ("कंप्यूटर लैब के सिस्टम काम नहीं कर रहे हैं", "Academics", "Medium"),
    ("कक्षा में पंखा और लाइट खराब हैं", "Academics", "Low"),
    # Kannada - Academics
    ("ತರಗತಿಯ ಪ್ರೊಜೆಕ್ಟರ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "Academics", "Medium"),
    ("ಅಧ್ಯಾಪಕರು ನಿಯಮಿತವಾಗಿ ತರಗತಿಗಳನ್ನು ತೆಗೆದುಕೊಳ್ಳುತ್ತಿಲ್ಲ", "Academics", "High"),
    ("ನನ್ನ ಹಾಜರಾತಿ ತಪ್ಪಾಗಿ ದಾಖಲಾಗಿದೆ", "Academics", "High"),
    ("ಪಠ್ಯಕ್ರಮ ಇನ್ನೂ ಪೂರ್ಣಗೊಂಡಿಲ್ಲ", "Academics", "High"),
    ("ಲ್ಯಾಬ್ ಕಂಪ್ಯೂಟರ್‌ಗಳು ಸರಿಯಾಗಿ ಕಾರ್ಯನಿರ್ವಹಿಸುತ್ತಿಲ್ಲ", "Academics", "Medium"),
    ("ತರಗತಿಯ ಫ್ಯಾನ್ ಮತ್ತು ದೀಪಗಳು ಹಾಳಾಗಿವೆ", "Academics", "Low"),

    # --- EXAMINATION ---
    ("My examination results are incorrect", "Examination", "High"),
    ("Incorrect marks displayed in examination results", "Examination", "High"),
    ("Wrong grade sheet issued for semester 4 exams", "Examination", "High"),
    ("Internal marks are missing from my final marksheet", "Examination", "High"),
    ("Marked absent in exam even though I attended it", "Examination", "High"),
    ("Hall ticket has not been generated and exam is tomorrow", "Examination", "High"),
    ("Admit card contains wrong subject code and photo", "Examination", "High"),
    ("Revaluation result is delayed for over two months", "Examination", "High"),
    ("Paper rechecking application status is not updating", "Examination", "Medium"),
    ("Exam timetable clashes with two exams on the same day", "Examination", "High"),
    ("Question paper had out of syllabus questions", "Examination", "High"),
    ("Supplementary exam registration link is broken", "Examination", "High"),
    ("Final semester transcript is not issued yet", "Examination", "Medium"),
    ("Exam seating arrangement was confusing and poorly managed", "Examination", "Low"),
    ("Need duplicate marks card for semester 2", "Examination", "Low"),
    ("Provisional degree certificate has a spelling mistake", "Examination", "Medium"),
    ("Exam portal crashed while submitting online exam answers", "Examination", "High"),
    ("CGPA calculation formula error in student portal", "Examination", "High"),
    ("Backlog exam results are still showing withheld", "Examination", "High"),
    ("Invigilator distributed question papers fifteen minutes late", "Examination", "Medium"),
    ("Exam fee paid but hall ticket is still blocked", "Examination", "High"),
    ("Request for exam date sheet change notice earlier", "Examination", "Low"),
    ("Photocopy of evaluated answer script not received", "Examination", "Medium"),
    ("Grace marks policy not applied to my borderline paper", "Examination", "Medium"),
    # Hindi - Examination
    ("मेरे परीक्षा परिणाम गलत दिखाई दे रहे हैं", "Examination", "High"),
    ("हॉल टिकट अभी तक डाउनलोड नहीं हुआ है", "Examination", "High"),
    ("एडमिट कार्ड में मेरा विषय कोड गलत है", "Examination", "High"),
    ("पुनर्मूल्यांकन का परिणाम बहुत देर से आ रहा है", "Examination", "Medium"),
    ("मार्कशीट में आंतरिक अंक गायब हैं", "Examination", "High"),
    ("परीक्षा समय सारणी में दो परीक्षाएं एक ही दिन हैं", "Examination", "High"),
    # Kannada - Examination
    ("ನನ್ನ ಪರೀಕ್ಷಾ ಫಲಿತಾಂಶ ತಪ್ಪಾಗಿದೆ", "Examination", "High"),
    ("ಹಾಲ್ ಟಿಕೆಟ್ ಇನ್ನೂ ಬಂದಿಲ್ಲ ನಾಳೆ ಪರೀಕ್ಷೆ ಇದೆ", "Examination", "High"),
    ("ಮರುಮೌಲ್ಯಮಾಪನ ಫಲಿತಾಂಶ ವಿಳಂಬವಾಗಿದೆ", "Examination", "Medium"),
    ("ಅಂಕಪಟ್ಟಿಯಲ್ಲಿ ಆಂತರಿಕ ಅಂಕಗಳು ತಪ್ಪಾಗಿವೆ", "Examination", "High"),
    ("ಪರೀಕ್ಷಾ ವೇಳಾಪಟ್ಟಿಯಲ್ಲಿ ಎರಡು ಪರೀಕ್ಷೆಗಳು ಒಂದೇ ದಿನ ಇವೆ", "Examination", "High"),
    ("ಅಂಕಪಟ್ಟಿಯಲ್ಲಿ ನನ್ನ ಹೆಸರು ತಪ್ಪಾಗಿ ಮುದ್ರಿತವಾಗಿದೆ", "Examination", "Medium"),

    # --- ADMINISTRATION ---
    ("Student ID card is damaged and replacement is delayed", "Administration", "Medium"),
    ("Bonafide certificate request pending for three weeks", "Administration", "Medium"),
    ("Transfer certificate and leaving certificate not issued", "Administration", "High"),
    ("Name spelling mistake in official college records", "Administration", "Medium"),
    ("Bus pass renewal office is closed during working hours", "Administration", "Medium"),
    ("College transport bus is arriving late every morning", "Administration", "Medium"),
    ("Parking area security is poor and bike helmet was stolen", "Administration", "High"),
    ("Student portal login credentials stopped working", "Administration", "Medium"),
    ("Email ID and campus wifi access not activated for new students", "Administration", "Medium"),
    ("Office staff at reception desk are rude and unhelpful", "Administration", "Medium"),
    ("No proper signage to locate administrative offices", "Administration", "Low"),
    ("Scholarship verification form not forwarded by admin office", "Administration", "High"),
    ("Migration certificate urgently required for higher studies", "Administration", "High"),
    ("Campus drinking water cooler near main block is broken", "Administration", "High"),
    ("Canteen hygiene and food quality near admin block is bad", "Administration", "High"),
    ("Lift in academic main block is stuck and unsafe", "Administration", "High"),
    ("Emergency medical first aid room is locked during college hours", "Administration", "High"),
    ("Anti-ragging helpline contact board is missing", "Administration", "High"),
    ("Ragging incident reported near college gate urgent help", "Administration", "High"),
    ("College bus route needs an additional stop", "Administration", "Low"),
    ("Request to update parent phone number in ERP system", "Administration", "Low"),
    ("Document attestation takes too many visits to office", "Administration", "Low"),
    ("Security guard is missing at main entrance during night", "Administration", "High"),
    ("Campus washrooms in main building lack water and soap", "Administration", "High"),
    # Hindi - Administration
    ("मेरा छात्र पहचान पत्र अभी तक नहीं बना है", "Administration", "Medium"),
    ("बोनाफाइड प्रमाण पत्र के लिए आवेदन लंबित है", "Administration", "Medium"),
    ("ट्रांसफर सर्टिफिकेट तुरंत चाहिए लेकिन नहीं मिल रहा", "Administration", "High"),
    ("कॉलेज बस रोज देर से आती है", "Administration", "Medium"),
    ("मुख्य भवन की लिफ्ट खराब और असुरक्षित है", "Administration", "High"),
    ("कैंपस में वाईफाई काम नहीं कर रहा है", "Administration", "Low"),
    # Kannada - Administration
    ("ನನ್ನ ವಿದ್ಯಾರ್ಥಿ ಗುರುತಿನ ಚೀಟಿ ಇನ್ನೂ ಸಿಕ್ಕಿಲ್ಲ", "Administration", "Medium"),
    ("ಬೋನಫೈಡ್ ಪ್ರಮಾಣಪತ್ರ ಅರ್ಜಿ ಬಾಕಿ ಇದೆ", "Administration", "Medium"),
    ("ವರ್ಗಾವಣೆ ಪ್ರಮಾಣಪತ್ರ ತುರ್ತಾಗಿ ಬೇಕಾಗಿದೆ", "Administration", "High"),
    ("ಕಾಲೇಜು ಬಸ್ ಪ್ರತಿದಿನ ತಡವಾಗಿ ಬರುತ್ತಿದೆ", "Administration", "Medium"),
    ("ಕ್ಯಾಂಪಸ್ ವೈಫೈ ಸರಿಯಾಗಿ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "Administration", "Low"),
    ("ಮುಖ್ಯ ಕಟ್ಟಡದ ಶೌಚಾಲಯಗಳಲ್ಲಿ ನೀರು ಬರುತ್ತಿಲ್ಲ", "Administration", "High"),

    # --- HOSTEL ---
    ("Hostel drinking water is not clean", "Hostel", "High"),
    ("Dirty and foul smelling water coming from hostel taps", "Hostel", "High"),
    ("Hostel bathroom is very dirty and not cleaned daily", "Hostel", "High"),
    ("No water supply in boys hostel second floor since morning", "Hostel", "High"),
    ("Hostel mess food is stale and caused stomach infection", "Hostel", "High"),
    ("Insect found in hostel mess dinner food", "Hostel", "High"),
    ("Power cut and no backup generator in girls hostel", "Hostel", "High"),
    ("Electrical short circuit sparking in hostel room 112", "Hostel", "High"),
    ("Hostel wifi router is disconnected in B block", "Hostel", "Medium"),
    ("Hostel room door lock and window latch are broken", "Hostel", "High"),
    ("Broken bed cot and torn mattress in hostel room", "Hostel", "Medium"),
    ("Ceiling fan in hostel room 305 is making loud noise", "Hostel", "Low"),
    ("Hot water geyser in hostel bathroom is not working", "Hostel", "Medium"),
    ("Hostel laundry washing machine is out of order", "Hostel", "Low"),
    ("Mosquito menace and clogged drains around hostel block", "Hostel", "Medium"),
    ("Loud noise and disturbance late at night in hostel corridor", "Hostel", "Medium"),
    ("Hostel warden is unavailable to approve leave pass", "Hostel", "Medium"),
    ("Hostel room allotment list has not been published", "Hostel", "Medium"),
    ("Leaking roof in hostel room during rain", "Hostel", "High"),
    ("Hostel curfew timings are inconsistent and unclear", "Hostel", "Low"),
    ("Garbage bins in hostel corridor are overflowing", "Hostel", "Medium"),
    ("Need extra study table and chair in shared hostel room", "Hostel", "Low"),
    ("Stray dogs entering hostel premises at night", "Hostel", "High"),
    ("Hostel lift is not functioning for physically challenged students", "Hostel", "High"),
    # Hindi - Hostel
    ("हॉस्टल में पीने का पानी साफ नहीं है", "Hostel", "High"),
    ("हॉस्टल का बाथरूम बहुत गंदा है", "Hostel", "High"),
    ("हॉस्टल मेस का खाना खराब है और बदबू आ रही है", "Hostel", "High"),
    ("हॉस्टल में सुबह से बिजली नहीं है", "Hostel", "High"),
    ("हॉस्टल कमरे का पंखा काम नहीं कर रहा है", "Hostel", "Low"),
    ("हॉस्टल का वाईफाई बहुत धीमा है", "Hostel", "Medium"),
    # Kannada - Hostel
    ("ಹಾಸ್ಟೆಲ್‌ನಲ್ಲಿ ಕುಡಿಯುವ ನೀರು ಸ್ವಚ್ಛವಾಗಿಲ್ಲ", "Hostel", "High"),
    ("ಹಾಸ್ಟೆಲ್ ಶೌಚಾಲಯ ತುಂಬಾ ಕೊಳಕಾಗಿದೆ", "Hostel", "High"),
    ("ಹಾಸ್ಟೆಲ್ ಮೆಸ್ ಊಟದ ಗುಣಮಟ್ಟ ತುಂಬಾ ಕೆಟ್ಟದಾಗಿದೆ", "Hostel", "High"),
    ("ಹಾಸ್ಟೆಲ್‌ನಲ್ಲಿ ವಿದ್ಯುತ್ ಸಂಪರ್ಕ ಕಡಿತಗೊಂಡಿದೆ", "Hostel", "High"),
    ("ಹಾಸ್ಟೆಲ್ ಕೊಠಡಿಯ ಫ್ಯಾನ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "Hostel", "Low"),
    ("ಹಾಸ್ಟೆಲ್ ಬ್ಲಾಕ್ ಬಿ ವೈಫೈ ಬರುತ್ತಿಲ್ಲ", "Hostel", "Medium"),

    # --- LIBRARY ---
    ("Library books are unavailable for core engineering subjects", "Library", "Medium"),
    ("Latest edition textbooks are missing from central library", "Library", "Medium"),
    ("Reading room air conditioning is not working", "Library", "Low"),
    ("Library is closed early before scheduled evening hours", "Library", "Medium"),
    ("Online digital library journal subscription link is broken", "Library", "Medium"),
    ("Library catalog search terminal is out of order", "Library", "Low"),
    ("Noisy students disturbing silence in quiet reading zone", "Library", "Low"),
    ("Incorrect late fine charged even though I returned book on time", "Library", "Medium"),
    ("Library membership card not activated for first year student", "Library", "Medium"),
    ("Need more reference books for competitive GATE exams", "Library", "Low"),
    ("Photocopy and printing machine inside library is jammed", "Library", "Low"),
    ("Power sockets near library study desks are dead", "Library", "Low"),
    ("Book renewal online option on library portal gives error", "Library", "Medium"),
    ("Library water dispenser is empty all afternoon", "Library", "Low"),
    ("Borrowed book was wrongly shown as overdue on my account", "Library", "Medium"),
    ("Missing pages inside issued textbook", "Library", "Low"),
    ("Need extended library timings during semester exams", "Library", "Medium"),
    ("Research paper IEEE PDF access denied inside library", "Library", "Medium"),
    ("Dusty shelves and poor lighting in stack section", "Library", "Low"),
    ("Barcode scanner fails to issue books causing long queue", "Library", "Low"),
    ("Library clearance certificate delayed during final semester", "Library", "High"),
    ("All copies of operating systems book are issued out", "Library", "Low"),
    ("Insufficient chairs in library reading hall during exams", "Library", "Medium"),
    ("Book bank issue date was not notified properly", "Library", "Low"),
    # Hindi - Library
    ("लाइब्रेरी में पाठ्यक्रम की किताबें उपलब्ध नहीं हैं", "Library", "Medium"),
    ("समय पर किताब लौटाने के बाद भी जुर्माना लगा दिया गया", "Library", "Medium"),
    ("लाइब्रेरी के रीडिंग रूम में शोर बहुत ज्यादा है", "Library", "Low"),
    ("डिजिटल लाइब्रेरी और ई-जर्नल लिंक काम नहीं कर रहा", "Library", "Medium"),
    ("परीक्षा के समय लाइब्रेरी का समय बढ़ाया जाए", "Library", "Medium"),
    ("लाइब्रेरी की फोटोकॉपी मशीन खराब है", "Library", "Low"),
    # Kannada - Library
    ("ಗ್ರಂಥಾಲಯದಲ್ಲಿ ಪಠ್ಯಪುಸ್ತಕಗಳು ಲಭ್ಯವಿಲ್ಲ", "Library", "Medium"),
    ("ಪುಸ್ತಕವನ್ನು ಸಮಯಕ್ಕೆ ಹಿಂದಿರುಗಿಸಿದರೂ ದಂಡ ವಿಧಿಸಲಾಗಿದೆ", "Library", "Medium"),
    ("ಗ್ರಂಥಾಲಯದ ಓದುವ ಕೋಣೆಯಲ್ಲಿ ತುಂಬಾ ಗದ್ದಲವಿದೆ", "Library", "Low"),
    ("ಡಿಜಿಟಲ್ ಲೈಬ್ರರಿ ಲಿಂಕ್ ತೆರೆಯುತ್ತಿಲ್ಲ", "Library", "Medium"),
    ("ಪರೀಕ್ಷೆಯ ಸಮಯದಲ್ಲಿ ಗ್ರಂಥಾಲಯದ ಸಮಯ ವಿಸ್ತರಿಸಬೇಕು", "Library", "Medium"),
    ("ಗ್ರಂಥಾಲಯದ ಪ್ರಿಂಟರ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "Library", "Low"),

    # --- ACCOUNTS & FEES ---
    ("Fee payment is deducted but not updated on portal", "Accounts & Fees", "High"),
    ("Double payment deducted from bank account for tuition fee", "Accounts & Fees", "High"),
    ("Fee payment issue online transaction failed money debited", "Accounts & Fees", "High"),
    ("Tuition fee receipt not generated after UPI transfer", "Accounts & Fees", "High"),
    ("Wrong late fee penalty added to my semester invoice", "Accounts & Fees", "Medium"),
    ("Scholarship amount has not been credited to my account", "Accounts & Fees", "High"),
    ("Caution deposit refund pending for six months after graduation", "Accounts & Fees", "Medium"),
    ("Hostel fee refund not processed after room cancellation", "Accounts & Fees", "Medium"),
    ("Unable to download fee structure breakdown for bank loan", "Accounts & Fees", "Medium"),
    ("Education loan fee demand letter delayed by accounts office", "Accounts & Fees", "High"),
    ("Accounts counter asks to pay fine without valid receipt", "Accounts & Fees", "High"),
    ("Payment gateway timeout while paying examination fee", "Accounts & Fees", "High"),
    ("Installment payment option disabled on student fee portal", "Accounts & Fees", "Medium"),
    ("Transport bus fee charged twice for the same semester", "Accounts & Fees", "Medium"),
    ("Need signed bonafide fee receipt for tax exemption", "Accounts & Fees", "Low"),
    ("Fee reminder SMS sent even though full fee is paid", "Accounts & Fees", "Low"),
    ("Wrong bank account details printed on college challan", "Accounts & Fees", "Medium"),
    ("Reimbursement check for conference paper not cleared", "Accounts & Fees", "Low"),
    ("Lab breakage charge deducted unfairly from deposit", "Accounts & Fees", "Medium"),
    ("Account statement shows unexplained miscellaneous charges", "Accounts & Fees", "Medium"),
    ("Challan verification taking more than five working days", "Accounts & Fees", "Medium"),
    ("Concession approved by principal not reflected in billing", "Accounts & Fees", "High"),
    ("Refund application form status is unreachable", "Accounts & Fees", "Low"),
    ("Scholarship portal bank account mismatch error", "Accounts & Fees", "High"),
    # Hindi - Accounts & Fees
    ("फीस का पैसा कट गया है लेकिन पोर्टल पर अपडेट नहीं हुआ", "Accounts & Fees", "High"),
    ("ट्यूशन फीस का भुगतान दो बार कट गया है", "Accounts & Fees", "High"),
    ("छात्रवृत्ति की राशि अभी तक खाते में नहीं आई है", "Accounts & Fees", "High"),
    ("फीस की रसीद डाउनलोड नहीं हो रही है", "Accounts & Fees", "Medium"),
    ("गलत लेट फीस जुर्माना जोड़ा गया है", "Accounts & Fees", "Medium"),
    ("कौशन डिपॉजिट रिफंड अभी तक नहीं मिला है", "Accounts & Fees", "Medium"),
    # Kannada - Accounts & Fees
    ("ಶುಲ್ಕದ ಹಣ ಕಡಿತವಾಗಿದೆ ಆದರೆ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ಅಪ್‌ಡೇಟ್ ಆಗಿಲ್ಲ", "Accounts & Fees", "High"),
    ("ಬೋಧನಾ ಶುಲ್ಕ ಎರಡು ಬಾರಿ ಕಡಿತವಾಗಿದೆ", "Accounts & Fees", "High"),
    ("ವಿದ್ಯಾರ್ಥಿವೇತನ ಹಣ ಇನ್ನೂ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ ಬಂದಿಲ್ಲ", "Accounts & Fees", "High"),
    ("ಶುಲ್ಕದ ರಶೀದಿ ಸಿಗುತ್ತಿಲ್ಲ", "Accounts & Fees", "Medium"),
    ("ತಪ್ಪಾದ ವಿಳಂಬ ಶುಲ್ಕ ದಂಡ ವಿಧಿಸಲಾಗಿದೆ", "Accounts & Fees", "Medium"),
    ("ಠೇವಣಿ ಮರುಪಾವತಿ ಇನ್ನೂ ಆಗಿಲ್ಲ", "Accounts & Fees", "Medium"),

    # --- PLACEMENT & TRAINING ---
    ("Placement training sessions are not conducted regularly", "Placement & Training", "Medium"),
    ("Placement opportunities are not provided to our branch", "Placement & Training", "High"),
    ("Resume shortlisting criteria are unclear and unfair", "Placement & Training", "High"),
    ("Aptitude and coding mock test portal is not working", "Placement & Training", "Medium"),
    ("Offer letter from recruited company is delayed with no update", "Placement & Training", "High"),
    ("Company interview schedule was announced at last minute", "Placement & Training", "High"),
    ("Placement portal profile verification is stuck pending", "Placement & Training", "High"),
    ("Need soft skills and mock interview workshop sessions", "Placement & Training", "Low"),
    ("Eligibility cutoff wrongly blocked me from applying to drive", "Placement & Training", "High"),
    ("Internship NOC approval from placement cell is delayed", "Placement & Training", "High"),
    ("No core mechanical or civil companies invited for campus drive", "Placement & Training", "Medium"),
    ("Training trainer is skipping programming classes", "Placement & Training", "Medium"),
    ("Pre-placement talk venue had poor seating and audio", "Placement & Training", "Low"),
    ("Need career counseling and resume review guidance", "Placement & Training", "Low"),
    ("Placement WhatsApp group notifications are not reaching me", "Placement & Training", "Low"),
    ("Alumni mentorship session postponed without new date", "Placement & Training", "Low"),
    ("Company placement result announcement delayed for weeks", "Placement & Training", "Medium"),
    ("Internship stipend issue with college-referred startup", "Placement & Training", "High"),
    ("Technical bootcamp registration link is expired", "Placement & Training", "Low"),
    ("Mock group discussion feedback not shared with students", "Placement & Training", "Low"),
    ("Campus drive date clashes with university internal exam", "Placement & Training", "High"),
    ("Placement coordinator is not answering queries on email", "Placement & Training", "Medium"),
    ("Need Python and SQL placement preparation material", "Placement & Training", "Low"),
    ("Unfair blacklisting notice issued by placement office", "Placement & Training", "High"),
    # Hindi - Placement & Training
    ("प्लेसमेंट प्रशिक्षण सत्र नियमित रूप से नहीं हो रहे हैं", "Placement & Training", "Medium"),
    ("हमारी शाखा के लिए प्लेसमेंट के अवसर नहीं दिए जा रहे हैं", "Placement & Training", "High"),
    ("कंपनी का ऑफर लेटर अभी तक नहीं मिला है", "Placement & Training", "High"),
    ("इंटर्नशिप एनओसी स्वीकृति में देरी हो रही है", "Placement & Training", "High"),
    ("मॉक इंटरव्यू और एप्टीट्यूड टेस्ट की जरूरत है", "Placement & Training", "Low"),
    ("प्लेसमेंट पोर्टल पर मेरा प्रोफाइल अपडेट नहीं हो रहा", "Placement & Training", "Medium"),
    # Kannada - Placement & Training
    ("ಪ್ಲೇಸ್‌ಮೆಂಟ್ ತರಬೇತಿ ತರಗತಿಗಳು ನಡೆಯುತ್ತಿಲ್ಲ", "Placement & Training", "Medium"),
    ("ನಮ್ಮ ವಿಭಾಗಕ್ಕೆ ಪ್ಲೇಸ್‌ಮೆಂಟ್ ಅವಕಾಶಗಳು ಸಿಗುತ್ತಿಲ್ಲ", "Placement & Training", "High"),
    ("ಕಂಪನಿಯ ಆಫರ್ ಲೆಟರ್ ಇನ್ನೂ ಬಂದಿಲ್ಲ", "Placement & Training", "High"),
    ("ಇಂಟರ್ನ್‌ಶಿಪ್ ಎನ್‌ಒಸಿ ಅನುಮೋದನೆ ವಿಳಂಬವಾಗಿದೆ", "Placement & Training", "High"),
    ("ಮಾಕ್ ಇಂಟರ್ವ್ಯೂ ಮತ್ತು ರೆಸ್ಯೂಮ್ ತರಬೇತಿ ಬೇಕಾಗಿದೆ", "Placement & Training", "Low"),
    ("ಪ್ಲೇಸ್‌ಮೆಂಟ್ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ನನ್ನ ಪ್ರೊಫೈಲ್ ಪರಿಶೀಲನೆ ಬಾಕಿ ಇದೆ", "Placement & Training", "Medium"),
]


def build_classifier():
    """Create a multilingual-friendly TF-IDF + LogisticRegression pipeline."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, Pipeline

    features = FeatureUnion([
        (
            "word",
            TfidfVectorizer(
                ngram_range=(1, 2),
                sublinear_tf=True,
                token_pattern=r"(?u)\b\w+\b",
                min_df=1,
            ),
        ),
        (
            "char",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                sublinear_tf=True,
                min_df=1,
            ),
        ),
    ])
    return Pipeline([
        ("features", features),
        (
            "clf",
            LogisticRegression(
                C=4.0,
                max_iter=1000,
                class_weight="balanced",
                random_state=42,
            ),
        ),
    ])


def train_and_save() -> None:
    import joblib
    from sklearn.model_selection import cross_val_score, StratifiedKFold

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    texts = [row[0] for row in TRAINING_DATA]
    departments = [row[1] for row in TRAINING_DATA]
    urgencies = [row[2] for row in TRAINING_DATA]

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    dept_model = build_classifier()
    dept_scores = cross_val_score(dept_model, texts, departments, cv=cv, scoring="accuracy")
    dept_model.fit(texts, departments)
    joblib.dump(dept_model, DEPARTMENT_MODEL_PATH)

    urg_model = build_classifier()
    urg_scores = cross_val_score(urg_model, texts, urgencies, cv=cv, scoring="accuracy")
    urg_model.fit(texts, urgencies)
    joblib.dump(urg_model, URGENCY_MODEL_PATH)

    print(f"Department Model saved -> {DEPARTMENT_MODEL_PATH}")
    print(f"  5-fold CV accuracy: {dept_scores.mean():.3f} (+/- {dept_scores.std():.3f})")
    print(f"Urgency Model saved    -> {URGENCY_MODEL_PATH}")
    print(f"  5-fold CV accuracy: {urg_scores.mean():.3f} (+/- {urg_scores.std():.3f})")


if __name__ == "__main__":
    train_and_save()
