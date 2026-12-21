"""The library's book collection: 100 course texts, added by `flask seed-books`.

Each book is a library resource of type "book". Students request it like equipment; the
librarian approves the request, then the student collects it at the library desk (QR scan),
keeps it up to BOOK_LOAN_DAYS days and returns it.
The description holds the author, so searching "Sommerville" finds his book.
"""
from . import rules

BOOK_LOAN_DAYS = min(14, rules.MAX_LOAN_DAYS)   # longest loan for a book
BOOK_USES_BEFORE_CHECK = 100                     # condition check after this many loans
BOOK_CHECK_INTERVAL_DAYS = 365                   # ...or once a year

# shelf: (title, author)
BOOKS = {
    "Computing": [
        ("Software Engineering", "Ian Sommerville"),
        ("Software Engineering: A Practitioner's Approach", "Roger S. Pressman"),
        ("Clean Code", "Robert C. Martin"),
        ("The Pragmatic Programmer", "Andrew Hunt and David Thomas"),
        ("Design Patterns: Elements of Reusable Object-Oriented Software", "Erich Gamma et al."),
        ("Refactoring", "Martin Fowler"),
        ("Introduction to Algorithms", "Thomas H. Cormen et al."),
        ("Algorithms", "Robert Sedgewick and Kevin Wayne"),
        ("Database System Concepts", "Abraham Silberschatz et al."),
        ("Fundamentals of Database Systems", "Ramez Elmasri and Shamkant B. Navathe"),
        ("Computer Networking: A Top-Down Approach", "James F. Kurose and Keith W. Ross"),
        ("Computer Networks", "Andrew S. Tanenbaum"),
        ("Operating System Concepts", "Abraham Silberschatz et al."),
        ("Modern Operating Systems", "Andrew S. Tanenbaum"),
        ("Computer Organization and Design", "David A. Patterson and John L. Hennessy"),
        ("Artificial Intelligence: A Modern Approach", "Stuart Russell and Peter Norvig"),
        ("Hands-On Machine Learning", "Aurelien Geron"),
        ("Python Crash Course", "Eric Matthes"),
        ("Java: The Complete Reference", "Herbert Schildt"),
        ("The C Programming Language", "Brian W. Kernighan and Dennis M. Ritchie"),
        ("JavaScript: The Definitive Guide", "David Flanagan"),
        ("Learning React", "Alex Banks and Eve Porcello"),
        ("Flask Web Development", "Miguel Grinberg"),
        ("Head First Design Patterns", "Eric Freeman and Elisabeth Robson"),
        ("Systems Analysis and Design", "Alan Dennis et al."),
        ("Object-Oriented Software Engineering Using UML", "Bernd Bruegge and Allen H. Dutoit"),
        ("Software Testing: A Craftsman's Approach", "Paul C. Jorgensen"),
        ("Cryptography and Network Security", "William Stallings"),
        ("Computer Security: Principles and Practice", "William Stallings and Lawrie Brown"),
        ("Web Application Security", "Andrew Hoffman"),
        ("Human-Computer Interaction", "Alan Dix et al."),
        ("Don't Make Me Think", "Steve Krug"),
        ("Information Technology Project Management", "Kathy Schwalbe"),
        ("Discrete Mathematics and Its Applications", "Kenneth H. Rosen"),
        ("Introduction to the Theory of Computation", "Michael Sipser"),
    ],
    "Mathematics and statistics": [
        ("Calculus: Early Transcendentals", "James Stewart"),
        ("Linear Algebra and Its Applications", "David C. Lay"),
        ("Advanced Engineering Mathematics", "Erwin Kreyszig"),
        ("Probability and Statistics for Engineers and Scientists", "Ronald E. Walpole et al."),
        ("Statistics for Business and Economics", "Paul Newbold et al."),
        ("Numerical Methods for Engineers", "Steven C. Chapra and Raymond P. Canale"),
        ("Elementary Differential Equations", "William E. Boyce and Richard C. DiPrima"),
        ("Introduction to Operations Research", "Frederick S. Hillier and Gerald J. Lieberman"),
    ],
    "Business and management": [
        ("Principles of Marketing", "Philip Kotler and Gary Armstrong"),
        ("Marketing Management", "Philip Kotler and Kevin Lane Keller"),
        ("Management", "Stephen P. Robbins and Mary Coulter"),
        ("Organizational Behavior", "Stephen P. Robbins and Timothy A. Judge"),
        ("Human Resource Management", "Gary Dessler"),
        ("Strategic Management: Concepts and Cases", "Fred R. David"),
        ("Operations Management", "William J. Stevenson"),
        ("Business Research Methods", "Alan Bryman and Emma Bell"),
        ("Entrepreneurship: Theory, Process, Practice", "Donald F. Kuratko"),
        ("Business Communication Today", "Courtland L. Bovee and John V. Thill"),
        ("Supply Chain Management", "Sunil Chopra"),
        ("International Business", "Charles W. L. Hill"),
        ("Project Management: The Managerial Process", "Erik W. Larson and Clifford F. Gray"),
        ("Management Information Systems", "Kenneth C. Laudon and Jane P. Laudon"),
        ("Good to Great", "Jim Collins"),
    ],
    "Accounting and finance": [
        ("Financial Accounting", "Jerry J. Weygandt et al."),
        ("Frank Wood's Business Accounting", "Frank Wood and Alan Sangster"),
        ("Management Accounting", "Colin Drury"),
        ("Cost Accounting: A Managerial Emphasis", "Charles T. Horngren et al."),
        ("Auditing and Assurance Services", "Alvin A. Arens et al."),
        ("Corporate Finance", "Stephen A. Ross et al."),
        ("Principles of Corporate Finance", "Richard A. Brealey et al."),
        ("Financial Management: Theory and Practice", "Eugene F. Brigham and Michael C. Ehrhardt"),
        ("Investments", "Zvi Bodie et al."),
        ("Money, Banking and Financial Markets", "Frederic S. Mishkin"),
        ("Taxation: Policy and Practice", "Andy Lymer and John Hasseldine"),
        ("Public Finance", "Harvey S. Rosen and Ted Gayer"),
    ],
    "Economics": [
        ("Principles of Economics", "N. Gregory Mankiw"),
        ("Macroeconomics", "Olivier Blanchard"),
        ("Microeconomics", "Robert S. Pindyck and Daniel L. Rubinfeld"),
        ("Economic Development", "Michael P. Todaro and Stephen C. Smith"),
        ("Introductory Econometrics", "Jeffrey M. Wooldridge"),
        ("International Economics", "Paul R. Krugman et al."),
        ("Development as Freedom", "Amartya Sen"),
        ("Why Nations Fail", "Daron Acemoglu and James A. Robinson"),
    ],
    "Law": [
        ("Constitutional and Administrative Law", "Hilaire Barnett"),
        ("Contract Law", "Ewan McKendrick"),
        ("Criminal Law", "Jonathan Herring"),
        ("Tort Law", "Nicholas J. McBride and Roderick Bagshaw"),
        ("International Law", "Malcolm N. Shaw"),
        ("Company Law", "Alan Dignam and John Lowry"),
        ("Introduction to Legal Method", "John H. Farrar"),
        ("International Human Rights Law", "Daniel Moeckli et al."),
        ("Environmental Law", "Stuart Bell et al."),
    ],
    "Environment and development": [
        ("Environmental Science", "G. Tyler Miller and Scott Spoolman"),
        ("Introduction to Environmental Engineering", "Mackenzie L. Davis and David A. Cornwell"),
        ("Rural Development: Putting the Last First", "Robert Chambers"),
        ("Introduction to Geographic Information Systems", "Kang-tsung Chang"),
        ("Climate Change: The Science, Impacts and Solutions", "A. Barrie Pittock"),
        ("Natural Resource and Environmental Economics", "Roger Perman et al."),
    ],
    "Education and research": [
        ("Research Methods in Education", "Louis Cohen et al."),
        ("Research Design", "John W. Creswell and J. David Creswell"),
        ("Qualitative Research and Evaluation Methods", "Michael Quinn Patton"),
        ("How to Write a Thesis", "Umberto Eco"),
        ("Pedagogy of the Oppressed", "Paulo Freire"),
        ("Educational Psychology", "Anita Woolfolk"),
        ("The Craft of Research", "Wayne C. Booth et al."),
    ],
}

assert sum(len(v) for v in BOOKS.values()) == 100, "the collection should hold exactly 100 books"


def all_books():
    """Yield (title, author, shelf) for every book."""
    for shelf, books in BOOKS.items():
        for title, author in books:
            yield title, author, shelf


def seed_books():
    """Add any of the 100 books not already in the catalogue. Safe to run more than once."""
    from .extensions import db
    from .models import Resource

    existing = {name for (name,) in db.session.query(Resource.name)
                .filter(Resource.resource_type == "book")}
    added = 0
    for title, author, shelf in all_books():
        if title in existing:
            continue
        db.session.add(Resource(
            name=title[:120], area="library", resource_type="book",
            location=f"Library, {shelf} shelf",
            description=f"By {author}. Lent for up to {BOOK_LOAN_DAYS} days after the librarian "
                        "approves the request; collect and return it at the library desk.",
            is_equipment=True,          # collected and returned by QR scan, so loans are tracked
            requires_approval=True,     # the librarian approves each loan request
            max_hours=BOOK_LOAN_DAYS * 24,
            max_uses_before_service=BOOK_USES_BEFORE_CHECK,
            service_interval_days=BOOK_CHECK_INTERVAL_DAYS,
        ))
        added += 1
    db.session.commit()
    total = Resource.query.filter_by(resource_type="book").count()
    return f"Added {added} books ({total} books in the library now)."
