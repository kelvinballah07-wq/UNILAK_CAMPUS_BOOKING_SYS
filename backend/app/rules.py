"""Business rules of the booking system.

All the numbers the university may want to change live here, so they can be
adjusted without touching the rest of the code (NFR6 in Chapter 4).
"""

# --- Booking rules (Chapter 4, Table 4.6) ---
MAX_ADVANCE_DAYS = 14          # furthest ahead a booking can start
DEFAULT_MAX_HOURS = 4          # default longest booking for a resource
MAX_LOAN_DAYS = 14             # longest loan staff can allow for an equipment item
MAX_ROOM_HOURS = 24            # rooms and computers are booked by the hour, up to a day
ACTIVE_STATUSES = ("pending", "approved", "checked_out")  # block the slot

# --- Check-out window and no-shows (section 4.6.3) ---
CHECKOUT_EARLY_MINUTES = 15    # item can be collected this early
NO_SHOW_AFTER_MINUTES = 30     # not collected by start + 30 min -> no-show

# --- Reliability score (Table 4.7) ---
START_SCORE = 100
MAX_SCORE = 100
ON_TIME_BONUS = 2
LATE_PENALTY = 10
LATE_PENALTY_PER_EXTRA_DAY = 5
NO_SHOW_PENALTY = 5
SUSPEND_BELOW = 50
SUSPENSION_DAYS = 7
RESTORE_SCORE_AFTER_SUSPENSION = 60

# --- Maintenance auto-flag (section 4.6.5) ---
DEFAULT_MAX_USES_BEFORE_SERVICE = 50   # X
DEFAULT_SERVICE_INTERVAL_DAYS = 90     # Y

# --- Time zone used in notification and desk messages ---
LOCAL_TIMEZONE = "Africa/Kigali"

# --- Analytics ---
OPEN_HOURS_PER_DAY = 12   # used to compute utilization of a resource

# --- Scheduled checks ---
CHECKS_MIN_INTERVAL_SECONDS = 60  # how often requests may trigger the checks

# Longest feedback message staff can send with an approval or rejection
# Thesis library: past final-year projects students can read
THESIS_MIN_MARK = 14            # out of 20: only projects marked this or higher can be added
THESIS_MAX_BYTES = 20 * 1024 * 1024
THESIS_CHUNK_BYTES = 1024 * 1024   # PDFs are stored in 1 MB pieces (fits TiDB's row size limit)
THESIS_PAGE_ZOOM = 1.6
THESIS_TERMS = (
    "I will read these theses only for my own study. I will not screenshot, photograph, copy, "
    "share or publish any part of them. I understand that every page carries my name, registration "
    "number and the time I read it, that my reading is recorded, and that a copy found outside this "
    "system can be traced to me and reported to the university."
)          # page images are rendered at 1.6 x the PDF size
THESIS_DEPARTMENTS = ("Computing", "Business and management", "Accounting and finance", "Economics",
                      "Law", "Education", "Environment and development", "Other")

# Announcements from library or laboratory staff to students
ANNOUNCEMENT_TITLE_MAX = 120
ANNOUNCEMENT_MAX_CHARS = 1000
ANNOUNCEMENT_SHOWN_DAYS = 30   # without an end date, an announcement stays listed this long

FEEDBACK_MAX_CHARS = 500

# --- Opening hours (used until staff change them in Manage resources > Opening hours) ---
# weekday 0 = Monday ... 6 = Sunday; None = closed all day
DEFAULT_OPENING_HOURS = {
    "library": {0: ("07:00", "22:00"), 1: ("07:00", "22:00"), 2: ("07:00", "22:00"),
                3: ("07:00", "22:00"), 4: ("07:00", "22:00"), 5: ("08:00", "18:00"), 6: None},
    "laboratory": {0: ("08:00", "18:00"), 1: ("08:00", "18:00"), 2: ("08:00", "18:00"),
                   3: ("08:00", "18:00"), 4: ("08:00", "18:00"), 5: None, 6: None},
}

# --- Reminders (notification + email) ---
REMINDERS_ENABLED = True            # switch off to compare no-show and late rates without them
REMIND_BEFORE_START_MINUTES = 60    # "your booking starts soon / collect the item"
REMIND_BEFORE_DUE_MINUTES = 120     # "please return the item by ..."

# --- Waiting list ---
MAX_WAITLIST_ENTRIES = 5            # active waiting-list entries per student

# --- Sign-in protection ---
LOGIN_MAX_FAILURES = 5          # wrong passwords in a row before the account is locked
LOGIN_LOCK_MINUTES = 15         # how long it stays locked
INVITE_LINK_HOURS = 72         # how long a "set your password" invitation link works
IMPORT_MAX_ROWS = 2000         # most students in one class-list upload
REMEMBER_ME_DAYS = 30          # how long "Remember me" keeps someone signed in
LOGIN_ATTEMPTS_PER_IP = 20      # sign-in attempts per address per 15 minutes (any account)
EMAIL_REQUESTS_PER_IP = 5       # sign-ups, password-reset and verification emails per address per hour
