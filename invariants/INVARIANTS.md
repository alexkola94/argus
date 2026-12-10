# Invariants: Argus

Οι κανόνες ήρθαν από το operator repository στις 2026-12-11, με έγκριση του Alex (R1 το κομμάτι του Argus, R16· εδώ I1 και I16).
Ισχύουν μόνο όταν τους καλύπτει το `invariants.lock`.

## I1: Το Argus δημοσιεύει μόνο μετά από έλεγχο

- **Κανόνας:** Το Argus δημοσιεύει αυτόματα μόνο όταν το `srv-opp-review` επιστρέψει 0. Κάθε άλλο exit code σταματά πριν το `render.py`.
- **Ισχύει και:** για την εβδομαδιαία (`pipeline/run.sh`) και για την ημερήσια έκδοση (`pipeline/daily_run.sh`).
- **Test:** `invariants/tests/test_argus.py`, `Rule01PublishGate`

## I16: Κάθε είδηση έχει πραγματική πηγή

- **Κανόνας:** Το URL έρχεται από τον collector και ποτέ από το μοντέλο. Άκυρες ημερομηνίες παραλείπονται, και χαλασμένο JSON βγάζει την είδηση από το τεύχος.
- **Test:** `invariants/tests/test_argus.py`, `Rule16ArgusStories`
