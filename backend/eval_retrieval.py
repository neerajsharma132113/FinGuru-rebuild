"""Measures how well search finds the right note.

Questions are split in two groups. The thresholds and synonyms were tuned on "dev" only.
"test" questions were written before tuning and not looked at while tuning, so they show
how the search does on questions it has not been fitted to.

Run:  python eval_retrieval.py
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.rag import load_chunks, search_chunks

# (question, file that should answer it or None if the notes cannot answer, group)
TESTS = [
    # --- the original questions (EMI, emergency fund, savings) ---
    ("What is an EMI?", "emi.md", "dev"),
    ("How is an EMI split between interest and principal?", "emi.md", "dev"),
    ("Does a longer loan tenure cost more interest?", "emi.md", "dev"),
    ("Why does paying extra early save more interest?", "emi.md", "dev"),
    ("What is an emergency fund?", "emergency-fund.md", "dev"),
    ("How many months of expenses should I keep aside?", "emergency-fund.md", "dev"),
    ("Where should I keep my emergency money?", "emergency-fund.md", "dev"),
    ("What target does FinGuru use for emergency savings?", "emergency-fund.md", "dev"),
    ("What is the savings rate?", "savings-and-debt.md", "dev"),
    ("How do I calculate my savings rate?", "savings-and-debt.md", "dev"),
    ("What share of income should go to loan EMIs?", "savings-and-debt.md", "dev"),
    ("Why does FinGuru warn at 40 percent?", "savings-and-debt.md", "dev"),
    ("I want to put money aside for a rainy day", "emergency-fund.md", "dev"),
    ("How much of my salary can go to repayments?", "savings-and-debt.md", "dev"),
    # --- dev: new notes ---
    ("What is the 50/30/20 rule?", "budgeting.md", "dev"),
    ("How do I stop overspending each month?", "budgeting.md", "dev"),
    ("What is a good CIBIL score?", "credit-score.md", "dev"),
    ("Does checking my own credit score lower it?", "credit-score.md", "dev"),
    ("What happens if I only pay the minimum due on my card?", "credit-cards.md", "dev"),
    ("Why is credit card interest so high?", "credit-cards.md", "dev"),
    ("What is term insurance?", "insurance.md", "dev"),
    ("Do I need health insurance if my employer gives cover?", "insurance.md", "dev"),
    ("What is diversification?", "investing-basics.md", "dev"),
    ("Should I invest before clearing credit card debt?", "investing-basics.md", "dev"),
    ("What is a SIP?", "mutual-funds-and-sip.md", "dev"),
    ("What is NAV?", "mutual-funds-and-sip.md", "dev"),
    ("Which mutual fund should I buy?", "mutual-funds-and-sip.md", "dev"),
    ("What is the PPF lock-in period?", "fixed-deposits-ppf-nps.md", "dev"),
    ("What is a fixed deposit?", "fixed-deposits-ppf-nps.md", "dev"),
    ("What is the rule of 72?", "inflation-and-compounding.md", "dev"),
    ("What is inflation?", "inflation-and-compounding.md", "dev"),
    ("What should I do if I lose money in a UPI fraud?", "upi-and-fraud-safety.md", "dev"),
    ("Can someone ask for my OTP?", "upi-and-fraud-safety.md", "dev"),
    ("What is the difference between floating and fixed interest rate?", "home-loan-basics.md", "dev"),
    ("What costs come with buying a house besides the price?", "home-loan-basics.md", "dev"),
    ("What is the avalanche method?", "debt-repayment.md", "dev"),
    ("Which debt should I pay first?", "debt-repayment.md", "dev"),
    ("How much should I save each month for a goal?", "goal-planning.md", "dev"),
    ("Where should I keep money for a goal in two years?", "goal-planning.md", "dev"),
    ("What is the intrest on a home lon?", "home-loan-basics.md", "dev"),
    ("What is a fixd deposit?", "fixed-deposits-ppf-nps.md", "dev"),
    # --- dev: cannot be answered ---
    ("What is the best pizza in Mumbai?", None, "dev"),
    ("What is the current repo rate?", None, "dev"),
    ("Will Bitcoin go up next week?", None, "dev"),
    ("What is the weather in Delhi today?", None, "dev"),
    # --- test: held out ---
    ("What does pay yourself first mean?", "budgeting.md", "test"),
    ("How can I see where my money is going?", "budgeting.md", "test"),
    ("What does the Budgets page in FinGuru do?", "budgeting.md", "test"),
    ("What affects my credit score?", "credit-score.md", "test"),
    ("How do lenders judge whether I repay on time?", "credit-score.md", "test"),
    ("Should I pay my full credit card bill?", "credit-cards.md", "test"),
    ("What is the interest free period on a card?", "credit-cards.md", "test"),
    ("I keep carrying a balance on my card every month, is that bad?", "credit-cards.md", "test"),
    ("What should I check before buying a health policy?", "insurance.md", "test"),
    ("Which cover protects my family if I die?", "insurance.md", "test"),
    ("Are investment returns guaranteed?", "investing-basics.md", "test"),
    ("Where should I put money that I need in two years?", "investing-basics.md", "test"),
    ("What is an expense ratio?", "mutual-funds-and-sip.md", "test"),
    ("Is an index fund cheaper than an actively managed one?", "mutual-funds-and-sip.md", "test"),
    ("How can I invest a small amount every month?", "mutual-funds-and-sip.md", "test"),
    ("What happens if I break an FD early?", "fixed-deposits-ppf-nps.md", "test"),
    ("How can I save for retirement in India?", "fixed-deposits-ppf-nps.md", "test"),
    ("Why should I start investing early?", "inflation-and-compounding.md", "test"),
    ("How long will it take to double my money at 8 percent?", "inflation-and-compounding.md", "test"),
    ("What is a collect request scam?", "upi-and-fraud-safety.md", "test"),
    ("Someone called saying they are from my bank and asked me to install an app", "upi-and-fraud-safety.md", "test"),
    ("What is a down payment?", "home-loan-basics.md", "test"),
    ("Does prepaying a home loan help?", "home-loan-basics.md", "test"),
    ("What is the snowball method?", "debt-repayment.md", "test"),
    ("Should I take a new loan to clear an old one?", "debt-repayment.md", "test"),
    ("What makes a good savings goal?", "goal-planning.md", "test"),
    ("What does the Goals page in FinGuru show?", "goal-planning.md", "test"),
    ("What is an emergancy fund?", "emergency-fund.md", "test"),
    ("how does compund interest work", "inflation-and-compounding.md", "test"),
    ("what is a credt score", "credit-score.md", "test"),
    ("explain mutal fund sip", "mutual-funds-and-sip.md", "test"),
    ("How do I file my income tax return?", None, "test"),
    ("Who won the cricket match yesterday?", None, "test"),
    ("What is the gold price today?", None, "test"),
    ("Can you recommend a good movie?", None, "test"),
    ("How do I learn Python?", None, "test"),
]

chunks = load_chunks()


def old_search(question, top_k=3, min_score=0.1, min_coverage=0.0):
    """The first version of the search (plain TF-IDF), kept here for comparison."""
    texts = [c["text"] for c in chunks]
    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform(texts)
    scores = cosine_similarity(vectorizer.transform([question]), matrix)[0]
    analyzer = vectorizer.build_analyzer()
    words = set(analyzer(question))
    out = []
    for i in sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:top_k]:
        coverage = len(words & set(analyzer(chunks[i]["text"]))) / len(words) if words else 0.0
        if scores[i] >= min_score and coverage >= min_coverage:
            out.append({"source": chunks[i]["source"]})
    return out


def score(search, group, **settings):
    answerable = top1 = top3 = unanswerable = refused = 0
    misses = []
    for question, expected, g in TESTS:
        if g != group:
            continue
        sources = [r["source"] for r in search(question, **settings)]
        if expected is None:
            unanswerable += 1
            if not sources:
                refused += 1
            else:
                misses.append("SHOULD BE EMPTY: %s -> %s" % (question, sources[0]))
        else:
            answerable += 1
            top1 += bool(sources) and sources[0] == expected
            top3 += expected in sources
            if not sources or sources[0] != expected:
                misses.append("WRONG: %s -> %s (wanted %s)" % (question, sources[0] if sources else "nothing", expected))
    return {
        "top1": top1, "top3": top3, "answerable": answerable,
        "refused": refused, "unanswerable": unanswerable, "misses": misses,
    }


def line(label, r):
    return "%-34s top-1 %2d/%d | top-3 %2d/%d | correctly empty %d/%d" % (
        label, r["top1"], r["answerable"], r["top3"], r["answerable"], r["refused"], r["unanswerable"])


def new_search(question, **settings):
    return search_chunks(question, chunks, top_k=3, **settings)


if __name__ == "__main__":
    # The settings the app uses (see /ask in app/main.py)
    OLD = dict(min_score=0.1, min_coverage=0.5)
    NEW = dict(min_score=0.1, min_coverage=0.5)
    print("Notes: %d files, %d chunks" % (len({c["source"] for c in chunks}), len(chunks)))
    print("Questions: dev %d, test %d\n" % (
        sum(1 for t in TESTS if t[2] == "dev"), sum(1 for t in TESTS if t[2] == "test")))
    for group in ("dev", "test"):
        print(line("old search, " + group, score(old_search, group, **OLD)))
        print(line("new search, " + group, score(new_search, group, **NEW)))
        print()
    import sys
    if "--misses" in sys.argv:
        for group in ("dev", "test"):
            print("Misses of the new search on", group)
            for m in score(new_search, group, **NEW)["misses"]:
                print("  ", m)