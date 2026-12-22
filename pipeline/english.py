"""The words of the English edition, served under /en/. render.py looks up the Greek text; a missing line stops the
render, so a new Greek string cannot ship without its English one."""

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

STRINGS = {
    "Ειδήσεις τεχνητής νοημοσύνης στα ελληνικά": "AI news with a source for every story",
    "Ειδήσεις τεχνητής νοημοσύνης στα ελληνικά — εβδομαδιαία τεύχη και ημερήσιες συνόψεις.":
        "A weekly digest of AI news in plain English, with a link to the source of every story.",
    "Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά": "Weekly AI news in plain English",
    # Masthead and footer
    "Μετάβαση στο περιεχόμενο": "Skip to content",
    "Ανανέωση σελίδας": "Reloading the page",
    "Κύρια πλοήγηση": "Main navigation",
    "Πρωτοσέλιδο": "Front page",
    "Αρχείο": "Archive",
    "Πώς λειτουργεί": "How it works",
    "Σύγκριση εργαλείων": "Compare AI tools",
    # Issue
    "Τεύχος": "Issue",
    "ΤΕΥΧΟΣ": "ISSUE",
    "Νέα τεχνητής νοημοσύνης": "AI news",
    "Η εβδομάδα στην τεχνητή νοημοσύνη": "The week in artificial intelligence",
    "Η εικόνα της εβδομάδας": "This week at a glance",
    "θέματα": "stories",
    "πηγές": "sources",
    "λεπτά ανάγνωσης": "min read",
    "Στα {} θέματα": "See the {} stories",
    "Από την ίδια ομάδα": "From the same team",
    "Διαλέγετε εργαλείο AI; Το toolbout συγκρίνει εργαλεία ένα προς ένα, με πηγές και ημερομηνία σε κάθε σύγκριση.":
        "Choosing an AI tool? Toolbout compares tools one to one, with sources and a date on every comparison.",
    "Δείτε τις συγκρίσεις (στα αγγλικά)": "See the comparisons",
    # Story list
    "τεχνικό": "technical",
    "βίντεο": "video",
    "Διαβάστε την πηγή": "Read the source",
    "Δεν υπάρχουν θέματα σε αυτή την έκδοση.": "There are no stories in this edition.",
    "Αναζήτηση στο τεύχος": "Search this issue",
    "Τίτλος, πηγή ή λέξη…": "Title, source or word…",
    "Θέμα": "Topic",
    "Όλα τα θέματα": "All topics",
    "Καθαρισμός": "Clear",
    "Στο δελτίο": "In this issue",
    "Περιεχόμενα έκδοσης": "Contents of this issue",
    "Δεν βρέθηκαν θέματα. Δοκιμάστε άλλη λέξη ή κατηγορία.": "No stories found. Try another word or topic.",
    "Καθαρισμός φίλτρων": "Clear filters",
    # Story page
    "Αρχικός τίτλος:": "Original title:",
    "Διαβάστε το στο {}": "Read it on {}",
    "Ο τίτλος και η περίληψη γράφτηκαν με τεχνητή νοημοσύνη.": "The headline and the summary were written with AI.",
    "Διαβάστε ακόμα": "Read next",
    "Όλο το τεύχος, {} θέματα": "The whole issue, {} stories",
    # Archive
    "Το αρχείο όλων των τευχών του Argus — ειδήσεις τεχνητής νοημοσύνης στα ελληνικά.":
        "Every English issue of Argus, the weekly digest of AI news.",
    "Όλα τα τεύχη": "All issues",
    "Εβδομαδιαία τεύχη": "Weekly issues",
    "{} και άλλα {}": "{} and {} more",
    # Process page
    "Πώς λειτουργεί το Argus": "How Argus works",
    "Πηγές, σύνοψη με τεχνητή νοημοσύνη και διαφάνεια στο Argus.": "Sources, AI summaries and transparency at Argus.",
}

ABOUT = (
    "<p>Argus collects news about artificial intelligence and publishes it once a week, in Greek and in English. "
    "Every story links to its original source.</p>"
    "<h2>AI summaries</h2><p>The headlines, the summaries and the note that opens each issue are written with AI. "
    "They may contain mistakes or leave out important context. For details, and to check a claim, read the original source.</p>"
    "<h2>Dates and sources</h2><p>The date on a story is the date of the original publication. Each issue states the period "
    "it covers. The English edition starts later than the Greek one, so the Greek archive goes further back.</p>"
    "<h2>Choose how to read</h2><p>Search for a word or filter by topic inside an issue. Without JavaScript, every story "
    "stays readable. You can also follow the <a href='/en/feed.xml'>RSS feed</a>.</p>"
    "<a href='/en/archive.html'>Browse the archive →</a>"
)
