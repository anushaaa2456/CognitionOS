from dataclasses import dataclass
import re

from app.engines.ml_nlp import TfidfTopicMapper


@dataclass(frozen=True)
class TopicSpec:
    id: str
    unit_name: str
    topic_name: str
    description: str


def _keyword_baseline_predict(text: str, topics: list[TopicSpec]) -> list[str]:
    tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", text.lower()))
    scored: list[tuple[int, str]] = []
    for t in topics:
        t_tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", f"{t.topic_name} {t.description}".lower()))
        overlap = len(tokens & t_tokens)
        if overlap > 0:
            scored.append((overlap, t.id))
    scored.sort(reverse=True)
    return [tid for _, tid in scored[:2]]


def build_curated_pyq_benchmark() -> tuple[list[TopicSpec], list[tuple[str, str]]]:
    """
    36-question labelled university PYQ evaluation set across 12 topics
    (Signals & Systems, DBMS, Probability & Statistics), including paraphrased prompts
    and OCR-merged word noise.
    """
    topics = [
        TopicSpec("sig-lti", "Unit 1", "LTI Systems & Convolution", "Impulse response causality BIBO stability graphical convolution step response"),
        TopicSpec("sig-fourier", "Unit 2", "Fourier Series & Transform", "CTFT Parseval energy theorem duality Gibbs phenomenon frequency response sinc rect"),
        TopicSpec("sig-laplace", "Unit 3", "Laplace & Transfer Functions", "Region of Convergence ROC s-plane pole zero stability unilateral differential equation initial value"),
        TopicSpec("sig-sampling", "Unit 4", "Sampling Theorem & Aliasing", "Nyquist rate sampling frequency spectral replication aliasing zero order hold anti-aliasing filter"),
        TopicSpec("sig-ztrans", "Unit 5", "Z-Transform & Discrete ROC", "Bilateral z-transform unit circle stability difference equation inverse z partial fraction"),
        TopicSpec("dbms-relalg", "Unit 1", "Relational Algebra & SQL Joins", "Selection projection relational division outer join nested correlated SQL query tuple"),
        TopicSpec("dbms-norm", "Unit 2", "Functional Dependencies & BCNF", "Attribute closure canonical cover lossless join dependency preservation 3NF BCNF decomposition superkey"),
        TopicSpec("dbms-indexing", "Unit 3", "B+ Trees & File Organization", "Internal node order block size leaf split bulk loading clustered unclustered index pointers"),
        TopicSpec("dbms-tx", "Unit 4", "Serializability & 2PL Concurrency", "Precedence serialization graph conflict view serializability strict 2PL deadlock timestamp ordering"),
        TopicSpec("prob-bayes", "Unit 1", "Conditional Probability & Bayes Theorem", "Total probability theorem independence conditional posterior prior fault alarm sensitivity"),
        TopicSpec("prob-rv", "Unit 2", "Random Variables, PMF/PDF & Moments", "Poisson Exponential Normal distribution memoryless moment generating function MGF variance"),
        TopicSpec("prob-joint", "Unit 3", "Joint Distributions & Covariance", "Marginal PDF conditional expectation correlation covariance bivariate Gaussian independent"),
    ]

    labelled_questions = [
        # Signals (15)
        ("Determine whether a system with impulse response h(t) = e^{-3t}u(t) is causal and BIBO stable.", "sig-lti"),
        ("Evaluate the graphical convolution of two rectangular pulses x(t) and h(t).", "sig-lti"),
        ("State the necessary and sufficient condition on h(t) for an LTI system to be BIBO stable.", "sig-lti"),
        ("Using Parseval theorem and duality, compute the total energy of sinc(4t).", "sig-fourier"),
        ("Explain why Gibbs phenomenon overshoot persists near jump discontinuities in truncated Fourier series.", "sig-fourier"),
        ("Find the CTFT frequency response H(jω) of a causal continuous filter.", "sig-fourier"),
        ("Given H(s) = (s+3)/[(s+1)(s-2)], sketch the pole-zero plot and identify the ROC for causality.", "sig-laplace"),
        ("Solve the differential equation y''(t) + 3y'(t) + 2y(t) = u(t) using unilateral Laplace transform.", "sig-laplace"),
        ("LaplaceTransformRegion of ConvergenceROC and initial value theorem for s-plane poles.", "sig-laplace"),
        ("A cosine at 1400 Hz is sampled at 2000 Hz; determine the Nyquist rate and aliased output frequency.", "sig-sampling"),
        ("Explain spectral replication during impulse train sampling and anti-aliasing low-pass filtering.", "sig-sampling"),
        ("NyquistRate and ZeroOrderHold reconstruction distortion analysis.", "sig-sampling"),
        ("Find the inverse Z-transform of X(z) = z/(z^2 - 1.5z + 0.5) for ROC inside the unit circle |z| < 0.5.", "sig-ztrans"),
        ("Solve the linear constant-coefficient difference equation using bilateral Z-transform.", "sig-ztrans"),
        ("Check discrete-time stability by verifying whether all poles lie strictly inside |z| < 1.", "sig-ztrans"),
        # DBMS (12)
        ("Write a relational division expression to find students enrolled in every CS department course.", "dbms-relalg"),
        ("Compare left outer join and correlated nested SQL subqueries with EXISTS.", "dbms-relalg"),
        ("Express projection and selection over Student and Enrollment relations.", "dbms-relalg"),
        ("Compute attribute closure X+ and canonical cover Fc for the given set of functional dependencies.", "dbms-norm"),
        ("Decompose relation R(A,B,C,D) into Boyce-Codd Normal Form and test dependency preservation.", "dbms-norm"),
        ("Prove whether the binary decomposition R1, R2 satisfies the lossless join property.", "dbms-norm"),
        ("Calculate the maximum order p of a B+ tree internal node given 4096-byte block size and 8-byte pointers.", "dbms-indexing"),
        ("Compare clustered vs. unclustered secondary indexes during leaf node splitting.", "dbms-indexing"),
        ("Compute number of leaf blocks required for bulk loading 100,000 fixed-length records.", "dbms-indexing"),
        ("Construct the precedence graph for schedule S and verify conflict serializability.", "dbms-tx"),
        ("Compare Strict Two-Phase Locking (2PL) with Timestamp Ordering on deadlock prevention.", "dbms-tx"),
        ("PrecedenceGraph cycle detection and cascading abort recovery under 2PL.", "dbms-tx"),
        # Probability (9)
        ("A diagnostic sensor has 98% sensitivity and 5% false alarm rate; compute posterior P(Fault | Alarm).", "prob-bayes"),
        ("Apply the theorem of total probability across mutually exclusive system failure modes.", "prob-bayes"),
        ("Distinguish statistical independence from mutual exclusivity using conditional probability.", "prob-bayes"),
        ("Derive the Moment Generating Function (MGF) of an Exponential(λ) variable and prove memoryless property.", "prob-rv"),
        ("Compute E[X^2] and variance of a Poisson(μ) arrival count distribution.", "prob-rv"),
        ("Find the PDF of Y = 2X + 1 where X follows a standard Normal distribution.", "prob-rv"),
        ("Given joint PDF f(x,y) = 6xy^2 on [0,1]x[0,1], find marginal PDFs and Cov(X,Y).", "prob-joint"),
        ("Explain why zero covariance implies uncorrelatedness but not independence outside bivariate Gaussian.", "prob-joint"),
        ("Compute conditional expectation E[Y | X = x] and Pearson correlation coefficient.", "prob-joint"),
    ]
    return topics, labelled_questions


def run_pyq_benchmark() -> dict:
    topics, dataset = build_curated_pyq_benchmark()
    mapper = TfidfTopicMapper(topics)
    topic_ids = {t.id for t in topics}

    def _eval(predict_fn) -> dict:
        top1_hits = 0
        top2_hits = 0
        tp = {tid: 0 for tid in topic_ids}
        fp = {tid: 0 for tid in topic_ids}
        fn = {tid: 0 for tid in topic_ids}

        for text, gold in dataset:
            preds = predict_fn(text)
            top1 = preds[0] if preds else None
            if top1 == gold:
                top1_hits += 1
                tp[gold] += 1
            else:
                if top1 and top1 in fp:
                    fp[top1] += 1
                fn[gold] += 1
            if gold in preds[:2]:
                top2_hits += 1

        f1s = []
        for tid in topic_ids:
            prec = tp[tid] / max(1, tp[tid] + fp[tid])
            rec = tp[tid] / max(1, tp[tid] + fn[tid])
            f1s.append((2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0)

        n = len(dataset)
        return {
            "top1_accuracy": round(top1_hits / n, 4),
            "top2_recall": round(top2_hits / n, 4),
            "macro_f1": round(sum(f1s) / len(f1s), 4),
        }

    return {
        "questions_evaluated": len(dataset),
        "topic_count": len(topics),
        "keyword_overlap_baseline": _eval(lambda txt: _keyword_baseline_predict(txt, topics)),
        "cognitionos_dual_tfidf": _eval(
            lambda txt: [m.topic_id for m in mapper.map_text(txt, top_k=2)]
        ),
    }
