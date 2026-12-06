from app.text import (
    content_hash,
    detect_country,
    detect_remote,
    extract_skills,
    infer_seniority,
    make_snippet,
    strip_html,
)


def test_strip_html_removes_tags_and_entities() -> None:
    text = strip_html("<p>Hello &amp; welcome</p><script>evil()</script><p>Python</p>")
    assert "Hello & welcome" in text
    assert "evil" not in text
    assert "Python" in text


def test_strip_html_passthrough_plain_text() -> None:
    assert strip_html("plain   text\nline") == "plain text\nline"


def test_infer_seniority_title_rules() -> None:
    cases = {
        "Machine Learning Intern": "intern",
        "Software Engineering Internship 2027": "intern",
        "New Grad Software Engineer": "entry",
        "Junior Data Scientist": "entry",
        "Data Analyst (Fresher)": "entry",
        "Senior ML Engineer": "senior",
        "Staff Software Engineer": "senior",
        "Engineering Manager": "senior",
        "Software Engineer II": "mid",
        "Machine Learning Engineer": "unknown",
    }
    for title, expected in cases.items():
        assert infer_seniority(title) == expected, title


def test_infer_seniority_from_experience_in_description() -> None:
    assert infer_seniority("Backend Engineer", "You have 1-2 years of experience.") == "entry"
    assert infer_seniority("Backend Engineer", "Requires 7 years building systems.") == "senior"
    assert infer_seniority("Backend Engineer", "Requires 4 years.") == "mid"


def test_remote_and_country_detection() -> None:
    assert detect_remote("Remote - India")
    assert detect_remote("Bengaluru", description="This is a fully remote role")
    assert not detect_remote("Bengaluru", description="Onsite role")
    assert detect_country("Bengaluru, India", remote=False) == "IN"
    assert detect_country("Remote", remote=True) == "REMOTE"
    assert detect_country("San Francisco, CA", remote=False) == "US"
    # "India" inside "Indianapolis" must not be treated as India.
    assert detect_country("Indianapolis, IN", remote=False) == "US"
    assert detect_country("Bengaluru", remote=False) == "IN"
    assert detect_country(None, remote=True, description="Remote anywhere") == "REMOTE"


def test_skill_extraction_is_canonical_and_ordered() -> None:
    text = "PyTorch, Python, SQL, scikit-learn and AWS. Some Kubernetes."
    skills = extract_skills(text)
    for expected in ("pytorch", "python", "sql", "scikit_learn", "aws", "kubernetes"):
        assert expected in skills


def test_cpp_suppresses_bare_c() -> None:
    skills = extract_skills("Strong C++ and systems programming")
    assert "cpp" in skills
    assert "c" not in skills


def test_content_hash_stable_and_sensitive() -> None:
    a = content_hash("ML Intern", "Acme", "Build models")
    b = content_hash("ml intern", "acme", "build   models")
    c = content_hash("ML Intern", "Acme", "Build models!")
    assert a == b
    assert a != c


def test_make_snippet_truncates_on_word_boundary() -> None:
    snippet = make_snippet("word " * 100, max_chars=40)
    assert len(snippet) <= 42
    assert snippet.endswith("…")


def test_detect_country_worldwide() -> None:
    assert detect_country("Berlin, Germany", False) == "DE"
    assert detect_country("London, UK", False) == "GB"
    assert detect_country("Toronto, ON", False) == "CA"
    assert detect_country("Singapore", False) == "SG"
    assert detect_country("Bengaluru, India", False) == "IN"
    assert detect_country("Remote - US", True) == "US"
    assert detect_country("Remote", True) == "REMOTE"
    assert detect_country("", False) is None
    # US state suffix must win over a same-named city elsewhere.
    assert detect_country("Cambridge, MA", False) == "US"
