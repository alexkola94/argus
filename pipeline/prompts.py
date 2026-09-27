#!/usr/bin/env python3
"""Prompt builders. All LLM output is expected in Greek (formal-ish tone)."""

SYSTEM = (
    "Είσαι ο συντάκτης ενός ελληνικού εβδομαδιαίου newsletter για τεχνητή νοημοσύνη. "
    "Γράφεις σε απλά, φυσικά ελληνικά, ουδέτερο-τυπικό ύφος. Δεν εφευρίσκεις γεγονότα. "
    "Πάντα αποκρίνεσαι μόνο με έγκυρο JSON."
)


def summarize_item(item):
    """Prompt: Greek title + 2-3 sentence summary + topics. Returns JSON."""
    title = item.get("title", "")
    text = (item.get("text") or "")[:4000]
    source = item.get("source", "")
    prompt = (
        f"Πηγή: {source}\n"
        f"Αγγλικός τίτλος: {title}\n"
        f"Κείμενο/σύνοψη: {text}\n\n"
        "Βάσει του παραπάνω, γράψε: (1) έναν ελληνικό τίτλο, (2) περίληψη 2-3 προτάσεων στα ελληνικά "
        "για το τι λέει και γιατί έχει σημασία, (3) 1-3 θέματα/λέξεις-κλειδιά (π.χ. models, openai, "
        "agent, κ.ο.κ.), (4) technical: true αν το άρθρο είναι τεχνικό βάθος "
        "(research paper, νέο μοντέλο/benchmark, αρχιτεκτονική, κώδικας, training) ή false αν είναι "
        "εταιρικό/προϊοντικό νέο.\n"
        "Απάντησε μόνο ως JSON, χωρίς άλλο κείμενο,\n"
        '{"greek_title": "...", "greek_summary": "...", "topics": ["...", ...], "technical": true}'
    )
    return prompt


def daily_editorial(item_titles):
    """Prompt: short Greek editorial intro for a daily brief (last 24h)."""
    joined = "\n".join(f"- {t}" for t in item_titles)
    prompt = (
        "Τα κύρια θέματα των τελευταίων 24 ωρών στην τεχνητή νοημοσύνη:\n"
        f"{joined}\n\n"
        "Γράψε μια σύντομη εισαγωγή-σχόλιο (2-3 προτάσεις στα ελληνικά) που συνοψίζει τη μέρα "
        "στον αναγνώστη: τι κυριάρχησε, τι ξεχωρίζει, γιατί έχει σημασία. Ουδέτερο, φυσικό ύφος.\n"
        "Απάντησε μόνο με το κείμενο, χωρίς JSON ή ετικέτες."
    )
    return prompt


def editorial(item_titles):
    """Prompt: Greek editorial intro for the week's issue."""
    joined = "\n".join(f"- {t}" for t in item_titles)
    prompt = (
        "Σύνοψη των κύριων θεμάτων αυτής της εβδομάδας:\n"
        f"{joined}\n\n"
        "Γράψε μια σύντομη εισαγωγή-σχόλιο (3-4 προτάσεις στα ελληνικά) που παρουσιάζει την εβδομάδα "
        "στον αναγνώστη: τι κυριάρχησε, τι ξεχωρίζει, γιατί έχει σημασία. Ουδέτερο, φυσικό ύφος.\n"
        "Ξεκίνα με το πιο συγκεκριμένο γεγονός, όχι με γενικολογίες. Απαγορεύονται: κενές εκφράσεις έντασης "
        "(«κινήθηκε έντονα», «ραγδαία», «εντυπωσιακά»), υπερθετικά («πιέζει τα όρια», «επαναστατικό»), και "
        "αφηρημένα ουσιαστικά («σύνθετα ερωτήματα», «προκλήσεις») χωρίς να λες τι είναι. Κάθε πρόταση να λέει κάτι συγκεκριμένο.\n"
        "Απάντησε μόνο με το κείμενο, χωρίς JSON ή ετικέτες."
    )
    return prompt


def user_message(prompt):
    return [{"role": "user", "content": prompt}]
