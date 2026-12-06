from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    Assessment,
    AssessmentQuestion,
    Document,
    DocumentTopicMapping,
    Exam,
    ExamTopicScope,
    LearnerResponse,
    LearnerTopicState,
    Question,
    QuestionPaper,
    QuestionTopicMapping,
    Recommendation,
    StudyPlan,
    Subject,
    SyllabusTopic,
    TopicPrerequisite,
    User,
)


def clear_user_academic_data(db: Session, user_id: str) -> None:
    """Delete all user-owned subjects, states, recommendations, assessments, responses, and study plans."""
    for state in db.scalars(select(LearnerTopicState).where(LearnerTopicState.user_id == user_id)).all():
        db.delete(state)
    for rec in db.scalars(select(Recommendation).where(Recommendation.user_id == user_id)).all():
        db.delete(rec)
    for resp in db.scalars(select(LearnerResponse).where(LearnerResponse.user_id == user_id)).all():
        db.delete(resp)
    for assess in db.scalars(select(Assessment).where(Assessment.user_id == user_id)).all():
        db.delete(assess)
    for plan in db.scalars(select(StudyPlan).where(StudyPlan.user_id == user_id)).all():
        db.delete(plan)
    for subj in db.scalars(select(Subject).where(Subject.user_id == user_id)).all():
        db.delete(subj)
    db.flush()


def populate_rich_section20_workspace(db: Session, user: User) -> None:
    """Seed the 3-subject, 13-topic engineering semester scenario into PostgreSQL/SQLite."""
    now = datetime.now(timezone.utc)

    s_sig = Subject(
        user_id=user.id,
        code="EC-302",
        subject_name="Signals & Systems",
        semester="Sem V",
        credits=4,
        color_hex="#3D5AFE",
        description="Continuous & discrete-time LTI systems, Fourier, Laplace, and Z-transforms.",
    )
    s_dbms = Subject(
        user_id=user.id,
        code="CS-304",
        subject_name="Database Management Systems",
        semester="Sem V",
        credits=3,
        color_hex="#0D9488",
        description="Relational algebra, normalization, indexing, transactions, and concurrency control.",
    )
    s_prob = Subject(
        user_id=user.id,
        code="MA-201",
        subject_name="Engineering Probability & Statistics",
        semester="Sem V",
        credits=4,
        color_hex="#D97706",
        description="Random variables, joint distributions, Central Limit Theorem, and hypothesis testing.",
    )
    db.add_all([s_sig, s_dbms, s_prob])
    db.flush()

    topics_spec = [
        # Signals
        ("sig-lti", s_sig.id, "Unit 1: Time-Domain Analysis", "LTI Systems & Convolution", "Impulse response, causality, BIBO stability, and graphical convolution.", 3, 2.5, 0.90, "covered", [
            {"text": "An LTI system is BIBO stable if and only if its impulse response h(t) is absolutely integrable: ∫|h(t)|dt < ∞.", "provenance": "uploaded_source", "citation": "Lecture_02_LTI_Systems.pdf, p. 11"},
            {"text": "Graphical convolution requires folding h(τ) → h(-τ), shifting by t, multiplying with x(τ), and integrating over overlap limits.", "provenance": "uploaded_source", "citation": "Lecture_02_LTI_Systems.pdf, pp. 14–16"},
        ]),
        ("sig-fourier", s_sig.id, "Unit 2: Frequency Domain", "Fourier Series & Transform", "CTFT properties, Parseval theorem, duality, and frequency response of LTI systems.", 4, 3.5, 0.95, "covered", [
            {"text": "Multiplication in time domain maps to 1/(2π) times convolution in frequency domain; crucial for modulation analysis.", "provenance": "uploaded_source", "citation": "Fourier_Analysis_Notes.pdf, p. 8"},
        ]),
        ("sig-laplace", s_sig.id, "Unit 3: S-Domain Systems", "Laplace & Transfer Functions", "Region of Convergence (ROC), pole-zero stability, and unilateral differential equations.", 5, 4.0, 1.00, "covered", [
            {"text": "For a causal and stable LTI system, all poles of H(s) must lie strictly in the left-half s-plane, and the ROC must include the jω-axis.", "provenance": "uploaded_source", "citation": "Laplace_ROC_Deck.pptx, Slide 14"},
            {"text": "When applying unilateral Laplace to non-zero initial conditions, remember L{dy/dt} = sY(s) - y(0⁻) before solving for forced vs. natural response.", "provenance": "ai_explanation", "citation": "AI-generated study note (verify against tutorial sheet 4)"},
        ]),
        ("sig-sampling", s_sig.id, "Unit 4: Discretization", "Sampling Theorem & Aliasing", "Nyquist rate, spectral replication, zero-order hold, and anti-aliasing filters.", 3, 2.0, 0.80, "partial", [
            {"text": "Nyquist condition: f_s ≥ 2 f_max for bandlimited signals; undersampling folds high-frequency components into baseband.", "provenance": "uploaded_source", "citation": "Sampling_Handwritten_Scan.pdf, p. 3"},
            {"text": "Uploaded notes omit practical reconstruction with ZOH sinc droop; review standard textbook §7.2 if time permits.", "provenance": "external_reference", "citation": "Oppenheim & Willsky §7.2 (External reference — not in uploaded PDFs)"},
        ]),
        ("sig-ztrans", s_sig.id, "Unit 5: Discrete S-Domain", "Z-Transform & Discrete ROC", "Bilateral Z-transform, unit-circle stability criterion, and difference equations.", 4, 3.0, 0.85, "missing", [
            {"text": "No lecture PDF uploaded yet for Unit 5. AI baseline: A causal discrete LTI system is stable iff all poles lie strictly inside |z| < 1.", "provenance": "ai_explanation", "citation": "AI-generated placeholder (no uploaded source available)"},
        ]),
        # DBMS
        ("dbms-relalg", s_dbms.id, "Unit 1: Query Foundations", "Relational Algebra & SQL Joins", "Selection, projection, division operator, outer joins, and nested correlated queries.", 2, 2.0, 0.85, "covered", [
            {"text": "Relational division R ÷ S retrieves tuples in R associated with ALL tuples in S; commonly tested via double NOT EXISTS in SQL.", "provenance": "uploaded_source", "citation": "DBMS_Unit1_RelationalAlgebra.pdf, p. 19"},
        ]),
        ("dbms-norm", s_dbms.id, "Unit 2: Schema Design", "Functional Dependencies & BCNF", "Closure of attributes, canonical cover, lossless join, and 3NF vs. BCNF decomposition.", 4, 3.0, 1.00, "covered", [
            {"text": "3NF decomposition always guarantees both lossless-join and dependency preservation; BCNF guarantees lossless-join but may sacrifice dependency preservation.", "provenance": "uploaded_source", "citation": "DBMS_Normalization_Slides.pptx, Slide 22"},
        ]),
        ("dbms-indexing", s_dbms.id, "Unit 3: Storage & Indexing", "B+ Trees & File Organization", "Order calculation, leaf splitting, bulk loading, and clustered vs. unclustered indexes.", 4, 2.5, 0.80, "partial", [
            {"text": "In a B+ tree of block size B, record pointer P_r, and block pointer P_b: internal node order p satisfies p·P_b + (p-1)·K ≤ B.", "provenance": "uploaded_source", "citation": "DBMS_Indexing_Notes.pdf, p. 6"},
        ]),
        ("dbms-tx", s_dbms.id, "Unit 4: Transactions", "Serializability & 2PL Concurrency", "Precedence graphs, conflict vs. view serializability, strict 2PL, and deadlock prevention.", 5, 3.5, 0.95, "covered", [
            {"text": "A schedule is conflict-serializable iff its precedence (serialization) graph contains no directed cycles.", "provenance": "uploaded_source", "citation": "DBMS_Transactions_Notes.pdf, p. 12"},
        ]),
        # Probability
        ("prob-bayes", s_prob.id, "Unit 1: Foundations", "Conditional Probability & Bayes Theorem", "Total probability theorem, independence vs. mutual exclusivity, and Bayesian updating.", 2, 2.0, 0.80, "covered", [
            {"text": "Posterior P(H|E) = [P(E|H) · P(H)] / Σ P(E|H_k)P(H_k). Watch for base-rate fallacy traps in diagnostic test word problems.", "provenance": "uploaded_source", "citation": "Prob_Module1_Foundations.pdf, p. 9"},
        ]),
        ("prob-rv", s_prob.id, "Unit 2: Distributions", "Random Variables, PMF/PDF & Moments", "Poisson, Exponential, Normal distributions, MGFs, and transformations of variables.", 3, 3.0, 0.90, "covered", [
            {"text": "Memoryless property uniquely characterizes Geometric (discrete) and Exponential (continuous) distributions: P(X > s+t | X > s) = P(X > t).", "provenance": "uploaded_source", "citation": "Prob_Distributions_Handout.pdf, p. 15"},
        ]),
        ("prob-joint", s_prob.id, "Unit 3: Multivariate", "Joint Distributions & Covariance", "Marginal PDFs, conditional expectation, correlation coefficient, and bivariate normal.", 4, 3.0, 0.95, "partial", [
            {"text": "Zero covariance (Cov(X,Y)=0) implies uncorrelatedness, NOT independence—except in jointly Gaussian random variables.", "provenance": "uploaded_source", "citation": "Prob_Joint_RV_Scan.pdf, p. 4"},
        ]),
        ("prob-clt", s_prob.id, "Unit 4: Asymptotics", "Central Limit Theorem & Hypothesis Testing", "Sample mean distribution, z-tests, t-tests, p-values, and Type I / Type II errors.", 4, 3.5, 0.90, "missing", [
            {"text": "Uploaded notes end at Unit 3. AI baseline: For i.i.d. samples with finite μ and σ², √n(X̄ - μ)/σ converges in distribution to N(0, 1).", "provenance": "ai_explanation", "citation": "AI-generated placeholder (no uploaded PDF for Unit 4)"},
        ]),
    ]

    topic_by_key: dict[str, SyllabusTopic] = {}
    for key, sid, unit, name, desc, diff, hrs, rel, cov, notes in topics_spec:
        t = SyllabusTopic(
            subject_id=sid,
            unit_name=unit,
            topic_name=name,
            description=desc,
            estimated_difficulty=diff,
            estimated_hours=hrs,
            syllabus_relevance=rel,
            coverage_status=cov,
            summary_notes=notes,
        )
        db.add(t)
        topic_by_key[key] = t
    db.flush()

    prereq_edges = [
        ("sig-fourier", "sig-lti"),
        ("sig-laplace", "sig-lti"),
        ("sig-laplace", "sig-fourier"),
        ("sig-sampling", "sig-fourier"),
        ("sig-ztrans", "sig-laplace"),
        ("sig-ztrans", "sig-sampling"),
        ("dbms-norm", "dbms-relalg"),
        ("dbms-indexing", "dbms-relalg"),
        ("dbms-tx", "dbms-norm"),
        ("prob-rv", "prob-bayes"),
        ("prob-joint", "prob-rv"),
        ("prob-clt", "prob-joint"),
    ]
    for child, pre in prereq_edges:
        db.add(
            TopicPrerequisite(
                topic_id=topic_by_key[child].id,
                prerequisite_topic_id=topic_by_key[pre].id,
            )
        )

    exams_spec = [
        (s_sig.id, "Signals & Systems End-Sem", 6, "End-Semester", 100, 50, ["sig-lti", "sig-fourier", "sig-laplace", "sig-sampling", "sig-ztrans"]),
        (s_dbms.id, "DBMS Midterm Assessment", 10, "Midterm", 50, 30, ["dbms-relalg", "dbms-norm", "dbms-indexing", "dbms-tx"]),
        (s_prob.id, "Probability & Statistics Final", 14, "End-Semester", 100, 50, ["prob-bayes", "prob-rv", "prob-joint", "prob-clt"]),
    ]
    for sid, ename, days, etype, marks, weight, keys in exams_spec:
        ex = Exam(
            subject_id=sid,
            exam_name=ename,
            exam_date=now + timedelta(days=days),
            exam_type=etype,
            total_marks=marks,
            weight_percent=weight,
        )
        db.add(ex)
        db.flush()
        for k in keys:
            db.add(ExamTopicScope(exam_id=ex.id, topic_id=topic_by_key[k].id))

    docs_spec = [
        (s_sig.id, "Lecture_02_LTI_Systems.pdf", "PDF", 24, "clean_text", 96, [("sig-lti", "pp. 1–24", 0.95, True)]),
        (s_sig.id, "Fourier_Analysis_Notes.pdf", "PDF", 31, "clean_text", 93, [("sig-fourier", "pp. 1–26", 0.92, True), ("sig-sampling", "pp. 27–31", 0.68, False)]),
        (s_sig.id, "Laplace_ROC_Deck.pptx", "PPTX", 28, "clean_text", 91, [("sig-laplace", "Slides 1–28", 0.94, True)]),
        (s_sig.id, "Sampling_Handwritten_Scan.pdf", "Scanned Notes", 9, "partial_ocr", 64, [("sig-sampling", "pp. 1–9", 0.71, False)]),
        (s_dbms.id, "DBMS_Unit1_RelationalAlgebra.pdf", "PDF", 22, "clean_text", 97, [("dbms-relalg", "pp. 1–22", 0.96, True)]),
        (s_dbms.id, "DBMS_Normalization_Slides.pptx", "PPTX", 30, "clean_text", 94, [("dbms-norm", "Slides 1–30", 0.95, True)]),
        (s_dbms.id, "DBMS_Transactions_Notes.pdf", "PDF", 18, "clean_text", 92, [("dbms-tx", "pp. 1–18", 0.91, True), ("dbms-indexing", "pp. 16–18", 0.63, False)]),
        (s_prob.id, "Prob_Module1_Foundations.pdf", "PDF", 19, "clean_text", 95, [("prob-bayes", "pp. 1–19", 0.95, True)]),
        (s_prob.id, "Prob_Distributions_Handout.pdf", "PDF", 24, "clean_text", 90, [("prob-rv", "pp. 1–24", 0.92, True)]),
        (s_prob.id, "Prob_Joint_RV_Scan.pdf", "Scanned Notes", 11, "needs_manual_tagging", 52, [("prob-joint", "pp. 1–11", 0.59, False)]),
    ]
    for sid, fname, ftype, pages, pstatus, qual, mappings in docs_spec:
        doc = Document(
            subject_id=sid,
            file_name=fname,
            file_type=ftype,
            storage_path=f"./seed/{fname}",
            processing_status=pstatus,
            extraction_quality_percent=qual,
            page_count=pages,
        )
        db.add(doc)
        db.flush()
        for tkey, pref, conf, ver in mappings:
            db.add(
                DocumentTopicMapping(
                    document_id=doc.id,
                    topic_id=topic_by_key[tkey].id,
                    page_reference=pref,
                    mapping_confidence=conf,
                    user_verified=ver,
                )
            )

    papers_spec = [
        ("sig25", s_sig.id, "EC-302 End-Sem 2025", 2025, 100, 120),
        ("sig24", s_sig.id, "EC-302 End-Sem 2024", 2024, 100, 120),
        ("sig23", s_sig.id, "EC-302 End-Sem 2023", 2023, 100, 115),
        ("sig22", s_sig.id, "EC-302 End-Sem 2022", 2022, 100, 120),
        ("sig21", s_sig.id, "EC-302 End-Sem 2021", 2021, 100, 110),
        ("dbms25", s_dbms.id, "CS-304 Midterm 2025", 2025, 50, 60),
        ("dbms24", s_dbms.id, "CS-304 Midterm 2024", 2024, 50, 60),
        ("dbms23", s_dbms.id, "CS-304 Midterm 2023", 2023, 50, 55),
        ("prob25", s_prob.id, "MA-201 Final 2025", 2025, 100, 110),
        ("prob24", s_prob.id, "MA-201 Final 2024", 2024, 100, 110),
    ]
    paper_by_key: dict[str, QuestionPaper] = {}
    for pkey, sid, title, yr, maxm, availm in papers_spec:
        p = QuestionPaper(
            subject_id=sid,
            title=title,
            examination_year=yr,
            total_marks=maxm,
            total_available_marks=availm,
        )
        db.add(p)
        paper_by_key[pkey] = p
    db.flush()

    questions_spec = [
        ("sig25", s_sig.id, "State the necessary and sufficient condition for BIBO stability of a continuous-time LTI system in terms of its impulse response h(t).", 4, "Short Answer", "definition", 2, [("sig-lti", 4, 0.96, True)], ["h(t) must be square-integrable: ∫|h(t)|² dt < ∞", "h(t) must be absolutely integrable: ∫|h(t)| dt < ∞", "h(t) = 0 for all t < 0", "lim(t→∞) h(t) = 0"], 1, "Think about bounding |y(t)| when |x(t)| ≤ M_x for all t.", "An LTI system is BIBO stable iff ∫_{-∞}^{∞} |h(t)| dt < ∞.", "Lecture_02_LTI_Systems.pdf, p. 11"),
        ("sig25", s_sig.id, "Given H(s) = (s + 3) / [(s + 1)(s - 2)], choose the Region of Convergence (ROC) that makes the system BOTH causal and BIBO stable, or identify why none exists.", 12, "Numerical", "application", 4, [("sig-laplace", 12, 0.94, True)], ["ROC: Re(s) > -1 makes it causal and stable", "ROC: -1 < Re(s) < 2 makes it causal and stable", "ROC: Re(s) > 2 makes it causal, but it CANNOT be simultaneously stable", "ROC: Re(s) < -1 makes it causal and stable"], 2, "Causality requires ROC right of rightmost pole; stability requires jω-axis inclusion.", "Poles are at -1 and +2. Causality requires Re(s) > 2, excluding Re(s)=0.", "Laplace_ROC_Deck.pptx, Slide 14"),
        ("sig25", s_sig.id, "A causal LTI system described by y\"(t) + 3y'(t) + 2y(t) = x'(t) + x(t) has y(0⁻)=2, y'(0⁻)=-1, and x(t)=u(t). What is the zero-input response coefficient of e^{-t}?", 14, "Long Derivation", "application", 5, [("sig-laplace", 10, 0.91, True), ("sig-lti", 4, 0.72, False)], ["1", "2", "3", "-1"], 2, "Take unilateral Laplace with L{y\"} = s²Y(s) - s·y(0⁻) - y'(0⁻).", "(2s+5)/[(s+1)(s+2)] = 3/(s+1) - 1/(s+2), so coefficient of e^{-t} is 3.", "Laplace_ROC_Deck.pptx, Slides 19–21"),
        ("sig24", s_sig.id, "Define the Region of Convergence (ROC) of a bilateral Laplace transform X(s).", 4, "Short Answer", "definition", 2, [("sig-laplace", 4, 0.97, True)], ["Frequencies ω where X(jω)=0", "Complex s = σ + jω where ∫x(t)e^{-st}dt converges absolutely", "Left of all zeros", "Interval where x(t) ≠ 0"], 1, "Laplace convergence depends on damping σ.", "ROC is the set of s = σ + jω where ∫|x(t)e^{-σt}|dt < ∞.", "Laplace_ROC_Deck.pptx, Slide 5"),
        ("sig24", s_sig.id, "Using Parseval’s relation and the CTFT duality property, evaluate the energy of x(t) = sinc(4t).", 12, "Long Derivation", "application", 4, [("sig-fourier", 12, 0.89, True)], ["1/4", "1/2", "4", "π/4"], 0, "Compute energy in frequency domain using rect pulse.", "Using rect(t/T) ↔ T sinc(fT), ∫sinc²(4t)dt = 1/4.", "Fourier_Analysis_Notes.pdf, p. 17"),
        ("sig23", s_sig.id, "A continuous signal x(t) = cos(2π·600t) + 0.5 sin(2π·1400t) is sampled at f_s = 2000 Hz and passed through an ideal LPF of cutoff 1000 Hz. What frequencies appear at the output?", 10, "Numerical", "application", 4, [("sig-sampling", 7, 0.64, False), ("sig-fourier", 3, 0.61, False)], ["600 Hz and 1400 Hz", "600 Hz only (1400 Hz aliases to 600 Hz!)", "400 Hz and 600 Hz", "600 Hz and 800 Hz"], 1, "Check f_alias = |f_s - f| above 1000 Hz.", "1400 Hz folds to |2000 - 1400| = 600 Hz.", "Sampling_Handwritten_Scan.pdf, p. 6"),
        ("sig23", s_sig.id, "Prove the time-differentiation property of Laplace transform and find initial value of f(t) if F(s)=(2s+1)/(s²+3s+2).", 14, "Long Derivation", "application", 4, [("sig-laplace", 14, 0.93, True)], None, None, "Integrate ∫ f'(t)e^{-st}dt by parts; apply lim_{s→∞} sF(s).", "L{f'(t)} = sF(s) - f(0⁻); initial value f(0⁺) = lim_{s→∞} s(2s+1)/(s²+3s+2) = 2.", "Laplace_ROC_Deck.pptx, Slides 16–18"),
        ("sig22", s_sig.id, "Compute convolution y(t) = u(t) * e^{-2t}u(t) and sketch the result.", 10, "Numerical", "numerical", 3, [("sig-lti", 10, 0.91, True)], None, None, "Evaluate ∫_0^t e^{-2τ} dτ for t ≥ 0.", "y(t) = (1/2)(1 - e^{-2t})u(t).", "Lecture_02_LTI_Systems.pdf, p. 15"),
        ("sig22", s_sig.id, "Find inverse Z-transform of X(z) = z / (z² - 1.5z + 0.5) for ROC |z| > 1 and |z| < 0.5.", 12, "Numerical", "application", 4, [("sig-ztrans", 12, 0.88, True)], None, None, "Partial fractions: X(z)/z = 2/(z-1) - 2/(z-0.5).", "ROC |z|>1: x[n]=2(1-0.5^n)u[n]; ROC |z|<0.5: x[n]=-2(1-0.5^n)u[-n-1].", "AI baseline (Unit 5 PDF missing)"),
        ("sig21", s_sig.id, "Explain Gibbs phenomenon in truncated Fourier series approximations.", 8, "Short Answer", "conceptual", 3, [("sig-fourier", 8, 0.90, True)], None, None, "Consider overshoot near jump discontinuities as N → ∞.", "Truncating Fourier series near a discontinuity produces ~9% peak overshoot regardless of N.", "Fourier_Analysis_Notes.pdf, p. 12"),
        ("sig21", s_sig.id, "Determine transfer function and impulse response of a system with poles at s = -2 ± j3 and DC gain 1.", 14, "Numerical", "application", 4, [("sig-laplace", 14, 0.95, True)], None, None, "Denominator is (s+2)² + 3²; normalize H(0) = 1.", "H(s) = 13 / [(s+2)² + 9], h(t) = (13/3)e^{-2t}sin(3t)u(t).", "Laplace_ROC_Deck.pptx, Slide 23"),
        ("dbms25", s_dbms.id, "Define Boyce-Codd Normal Form (BCNF) and state how it differs from 3NF.", 5, "Short Answer", "definition", 2, [("dbms-norm", 5, 0.96, True)], ["Every non-trivial FD X→Y has Y prime", "Every non-trivial FD X→Y has X as a superkey", "No transitive dependencies", "Atomic attributes only"], 1, "3NF allows Y prime; BCNF removes that exception.", "A relation is in BCNF iff for every non-trivial FD X→Y, X is a superkey.", "DBMS_Normalization_Slides.pptx, Slide 18"),
        ("dbms25", s_dbms.id, "Given R(A,B,C,D) with FDs {AB → C, C → D, D → A}, decompose R into BCNF and determine dependency preservation.", 12, "Case Design", "application", 4, [("dbms-norm", 12, 0.93, True)], ["Always preserves all FDs", "R1(C,D), R2(D,A), R3(B,C) — lossless, AB → C NOT preserved", "R1(A,B,C), R2(C,D) preserves all FDs", "Cannot decompose losslessly"], 1, "Candidate keys are AB, BC, BD.", "Splitting by C→D and D→A yields R1(D,A), R2(C,D), R3(B,C) where AB→C is lost.", "DBMS_Normalization_Slides.pptx, Slides 22–24"),
        ("dbms25", s_dbms.id, "Test schedule S: R1(X), R2(X), W2(X), W1(X), R3(Y), W3(Y) for conflict serializability.", 10, "Numerical", "application", 4, [("dbms-tx", 10, 0.94, True)], ["Serializable T1→T2→T3", "Serializable T2→T1→T3", "NOT conflict serializable (cycle T1 ↔ T2)", "View serializable only"], 2, "Draw edges for R-W and W-W conflicts on X.", "R1(X) before W2(X) gives T1→T2; R2(X) before W1(X) gives T2→T1.", "DBMS_Transactions_Notes.pdf, p. 12"),
        ("dbms24", s_dbms.id, "Write a Relational Algebra expression to find students enrolled in ALL CS courses.", 8, "Short Answer", "application", 3, [("dbms-relalg", 8, 0.91, True)], None, None, "Use relational division ÷.", "π_{sid,cid}(Enrolled) ÷ π_{cid}(σ_{dept='CS'}(Course)).", "DBMS_Unit1_RelationalAlgebra.pdf, p. 19"),
        ("dbms24", s_dbms.id, "Compare Strict 2PL with Timestamp Ordering in handling cascading aborts and deadlocks.", 10, "Short Answer", "conceptual", 3, [("dbms-tx", 10, 0.89, True)], None, None, "Locks until commit vs. abort-on-conflict.", "Strict 2PL prevents cascading aborts but can deadlock; Timestamp Ordering is deadlock-free but may cascade aborts.", "DBMS_Transactions_Notes.pdf, pp. 14–16"),
        ("dbms23", s_dbms.id, "Calculate the maximum order of a B+ tree internal node for 4096-byte blocks, 12-byte keys, and 8-byte block pointers.", 8, "Numerical", "numerical", 3, [("dbms-indexing", 8, 0.67, False)], None, None, "Solve 8p + 12(p-1) ≤ 4096.", "20p ≤ 4108 ⇒ maximum order p = 205.", "DBMS_Indexing_Notes.pdf, p. 6"),
        ("dbms23", s_dbms.id, "Find the canonical cover of F = {A → BC, B → C, A → B, AB → C}.", 8, "Numerical", "application", 3, [("dbms-norm", 8, 0.94, True)], None, None, "Remove extraneous LHS/RHS attributes.", "Canonical cover Fc = {A → B, B → C}.", "DBMS_Normalization_Slides.pptx, Slide 14"),
        ("prob25", s_prob.id, "Given joint PDF f(x,y) = 6xy² for 0 < x < 1, 0 < y < 1, determine independence and compute Cov(X, Y).", 14, "Numerical", "application", 4, [("prob-joint", 14, 0.90, True)], ["Independent, Cov(X, Y) = 0", "Dependent, Cov = 1/12", "Independent, Cov = 1/6", "Dependent, Cov = 0"], 0, "Check if f(x,y) factors into g(x)h(y).", "f_X(x)=2x and f_Y(y)=3y² on [0,1]×[0,1], so independent and Cov=0.", "Prob_Joint_RV_Scan.pdf, p. 4"),
        ("prob25", s_prob.id, "State the Central Limit Theorem and explain when normal approximation to Binomial(n,p) holds.", 10, "Short Answer", "definition", 2, [("prob-clt", 10, 0.87, True)], None, None, "Check np ≥ 5 and n(1-p) ≥ 5.", "(X̄-μ)/(σ/√n) → N(0,1); Binomial approx holds when np ≥ 5 and n(1-p) ≥ 5.", "AI baseline (Unit 4 PDF missing)"),
        ("prob24", s_prob.id, "A sensor detector has 98% sensitivity and 5% false positive rate; prior fault rate is 2%. Find P(Fault | Alarm).", 10, "Numerical", "application", 3, [("prob-bayes", 10, 0.95, True)], None, None, "Apply Bayes theorem.", "P(F|A) = 0.0196 / (0.0196 + 0.049) ≈ 0.2857 (28.6%).", "Prob_Module1_Foundations.pdf, p. 9"),
        ("prob24", s_prob.id, "Derive the Moment Generating Function of Exponential(λ) and find E[X²].", 12, "Long Derivation", "numerical", 3, [("prob-rv", 12, 0.92, True)], None, None, "Integrate ∫_0^∞ e^{tx}λe^{-λx}dx for t < λ.", "M_X(t) = λ/(λ-t) for t < λ; E[X²] = M''(0) = 2/λ².", "Prob_Distributions_Handout.pdf, p. 15"),
    ]

    for pkey, sid, qtxt, marks, qfmt, ctype, diff, tmappings, opts, cidx, hint, sol, cit in questions_spec:
        q = Question(
            paper_id=paper_by_key[pkey].id,
            subject_id=sid,
            source_type="pyq",
            question_text=qtxt,
            marks=marks,
            question_format=qfmt,
            cognitive_type=ctype,
            difficulty=diff,
            options=opts,
            correct_option_index=cidx,
            hint=hint,
            solution_explanation=sol,
            source_citation=cit,
        )
        db.add(q)
        db.flush()
        for tkey, share, conf, ver in tmappings:
            db.add(
                QuestionTopicMapping(
                    question_id=q.id,
                    topic_id=topic_by_key[tkey].id,
                    marks_share=share,
                    mapping_confidence=conf,
                    user_verified=ver,
                )
            )

    states_spec = [
        ("sig-lti", 0.78, 0.86, 0.04, 4, 5, 3, 4, "assessed", 9, 2, 1.5),
        ("sig-fourier", 0.62, 0.74, 0.11, 4, 5, 2, 5, "assessed", 10, 4, 1.5),
        ("sig-laplace", 0.38, 0.68, 0.24, 8, 10, 3, 10, "assessed", 20, 3, 1.0),
        ("sig-sampling", 0.45, 0.70, 0.15, 2, 3, 1, 4, "assessed", 7, 5, 0.5),
        ("sig-ztrans", 0.20, 0.80, 0.0, 0, 0, 0, 0, "self_reported", 0, 9, 0.0),
        ("dbms-relalg", 0.85, 0.90, -0.02, 4, 4, 4, 5, "assessed", 9, 2, 1.5),
        ("dbms-norm", 0.56, 0.76, 0.14, 5, 6, 2, 5, "assessed", 11, 4, 1.0),
        ("dbms-indexing", 0.40, 0.72, 0.08, 2, 3, 1, 3, "self_reported", 2, 6, 0.5),
        ("dbms-tx", 0.48, 0.75, 0.18, 4, 5, 1, 4, "assessed", 9, 3, 1.0),
        ("prob-bayes", 0.82, 0.88, 0.03, 3, 3, 4, 5, "assessed", 8, 3, 1.5),
        ("prob-rv", 0.65, 0.79, 0.09, 3, 4, 3, 5, "assessed", 9, 5, 1.0),
        ("prob-joint", 0.42, 0.72, 0.12, 2, 3, 1, 4, "assessed", 7, 6, 0.5),
        ("prob-clt", 0.22, 0.85, 0.0, 0, 0, 0, 0, "self_reported", 0, 10, 0.0),
    ]
    for tkey, prof, ret, cal, dc, dt, ac, at, evs, evc, dsp, hdone in states_spec:
        db.add(
            LearnerTopicState(
                user_id=user.id,
                topic_id=topic_by_key[tkey].id,
                estimated_proficiency=prof,
                estimated_retention=ret,
                confidence_calibration=cal,
                definition_correct=dc,
                definition_total=dt,
                application_correct=ac,
                application_total=at,
                evidence_source=evs,
                evidence_count=evc,
                days_since_last_practice=dsp,
                hours_completed=hdone,
            )
        )

    # Seed baseline assessment interaction log so /users/me/performance & bootstrap have initial history
    first_q = db.scalar(select(Question).where(Question.subject_id == s_sig.id))
    if first_q is not None:
        a = Assessment(user_id=user.id, subject_id=s_sig.id, assessment_type="diagnostic")
        db.add(a)
        db.flush()
        aq = AssessmentQuestion(assessment_id=a.id, question_id=first_q.id, difficulty=first_q.difficulty)
        db.add(aq)
        db.flush()
        db.add(
            LearnerResponse(
                assessment_question_id=aq.id,
                user_id=user.id,
                topic_id=topic_by_key["sig-laplace"].id,
                cognitive_type="application",
                is_correct=False,
                response_time_seconds=95.0,
                confidence_rating=85.0,
                hints_used=0,
            )
        )

    db.commit()
