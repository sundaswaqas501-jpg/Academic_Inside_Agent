import json
import os
import sqlite3
import time
from contextlib import closing
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(
    page_title="QueryNova AI | Intelligent Data Assistant",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = Path(__file__).with_name("student.db")
MODEL_NAME = "openai/gpt-oss-20b"
MAX_RESULT_ROWS = 50
PDF_BRAND = "#0E7C86"

# ----------------------------- THEME ---------------------------------
if "theme" not in st.session_state:
    st.session_state.theme = "Dark"

with st.sidebar:
    st.markdown("## ✨ QueryNova AI")
    st.caption("INTELLIGENT DATA ASSISTANT")
    st.session_state.theme = st.radio(
        "Appearance", ["Dark", "Light"],
        index=0 if st.session_state.theme == "Dark" else 1,
        horizontal=True,
    )
    st.divider()

THEMES = {
    "Dark": dict(
        bg="#071A1F", panel="#0E2830", panel2="#143741", text="#EAF6F5", muted="#95B3B6",
        border="rgba(120,200,205,.20)", accent="#F2B53A", accent2="#38BDB0", on_accent="#1A1403",
        glow1="rgba(56,189,176,.20)", glow2="rgba(242,181,58,.13)",
        hero="#0B2A32 0%, #0F3F48 55%, #3A2E0E 100%", shadow="rgba(0,0,0,.35)",
    ),
    "Light": dict(
        bg="#EEF5F6", panel="#FFFFFF", panel2="#E3F0F1", text="#0C2A30", muted="#557378",
        border="rgba(12,60,70,.14)", accent="#0E7C86", accent2="#C98200", on_accent="#FFFFFF",
        glow1="rgba(14,124,134,.14)", glow2="rgba(201,130,0,.10)",
        hero="#FFFFFF 0%, #DDF0F1 55%, #FBEFD2 100%", shadow="rgba(12,60,70,.12)",
    ),
}
T = THEMES[st.session_state.theme]
dark = st.session_state.theme == "Dark"
bg, panel, panel2 = T["bg"], T["panel"], T["panel2"]
text, muted, border = T["text"], T["muted"], T["border"]
accent, accent2, on_accent = T["accent"], T["accent2"], T["on_accent"]

st.markdown(f"""
<style>
:root {{
  --qn-bg: {bg}; --qn-panel: {panel}; --qn-text: {text};
  --qn-muted: {muted}; --qn-border: {border}; --qn-accent: {accent};
}}
.stApp {{
  background:
    radial-gradient(ellipse at 10% 0%, {T['glow1']}, transparent 36%),
    radial-gradient(ellipse at 94% 6%, {T['glow2']}, transparent 30%),
    {bg};
  color: {text};
}}
.stApp, .stApp p, .stApp label, .stApp li {{ color: {text}; }}
.block-container {{max-width: 1480px; padding-top: 1.7rem; padding-bottom: 5rem;}}
[data-testid="stSidebar"] {{ background: {panel}; border-right: 1px solid {border}; }}
[data-testid="stSidebar"] * {{ color: {text}; }}
[data-testid="stMetric"] {{
  background: linear-gradient(145deg, {panel}, {panel2});
  border: 1px solid {border}; border-left: 4px solid {accent};
  border-radius: 16px; padding: 18px 20px;
  box-shadow: 0 8px 28px {T['shadow']};
}}
[data-testid="stMetricLabel"] p {{color:{muted} !important; font-weight:650;}}
[data-testid="stMetricValue"] {{color:{text} !important; font-weight:800;}}
[data-testid="stChatMessage"] {{
  background: {panel}; border: 1px solid {border};
  border-radius: 18px; padding: 14px 16px;
}}
.stTextInput input, .stTextArea textarea, [data-testid="stChatInput"] textarea {{
  background: {panel} !important; color: {text} !important;
  border: 1px solid {border} !important; border-radius: 13px !important;
}}
.stTextInput input:focus, [data-testid="stChatInput"] textarea:focus {{
  border-color: {accent} !important; box-shadow: 0 0 0 2px {accent}33 !important;
}}
div.stButton > button {{
  background: {panel}; color: {text};
  border-radius: 13px; border: 1px solid {border};
  min-height: 2.7rem; font-weight: 650; transition: all .18s ease;
}}
div.stButton > button:hover {{
  border-color: {accent}; color: {accent}; transform: translateY(-1px);
}}
div.stDownloadButton > button {{
  background: {accent}; color: {on_accent}; border: 0;
  border-radius: 13px; min-height: 2.7rem; font-weight: 750;
  transition: all .18s ease;
}}
div.stDownloadButton > button p {{ color: {on_accent} !important; }}
div.stDownloadButton > button:hover {{ filter: brightness(1.08); transform: translateY(-1px); }}
[data-testid="stTabs"] button {{font-weight:700; color:{muted};}}
[data-testid="stTabs"] button[aria-selected="true"] {{color:{accent};}}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {{background-color:{accent};}}
[data-testid="stExpander"] {{border:1px solid {border}; border-radius:14px; background:{panel};}}
.hero {{
  position:relative; overflow:hidden;
  padding:34px 36px; border-radius:24px;
  background: linear-gradient(115deg, {T['hero']});
  border:1px solid {border}; border-bottom:4px solid {accent};
  margin-bottom:24px; box-shadow: 0 16px 42px {T['shadow']};
}}
.hero:after {{
  content:"✦"; position:absolute; right:6%; top:4%;
  font-size:7rem; color:{accent}; opacity:.14;
}}
.hero-kicker {{font-size:.74rem; letter-spacing:.16em; font-weight:800; color:{accent};}}
.hero-title {{font-size:clamp(2.2rem,4.5vw,3.6rem); font-weight:900; margin:.35rem 0; color:{text}; letter-spacing:-.04em;}}
.hero-sub {{color:{muted}; font-size:1.05rem; max-width:760px;}}
.hero-byline {{display:inline-block; margin-top:18px; padding:7px 13px; border-radius:99px;
  border:1px solid {accent}; color:{text}; font-size:.88rem; font-weight:700;}}
.qn-footer {{
  margin-top:42px; padding:22px 12px 10px; text-align:center;
  border-top:1px solid {border}; color:{muted}; line-height:1.8;
}}
.qn-footer strong {{color:{text};}}
html, :root {{ color-scheme: {'dark' if dark else 'light'}; }}
[data-testid="stHeader"] {{ background: {bg} !important; }}
[data-testid="stHeader"] * {{ color: {text} !important; }}
[data-testid="stAlert"], [data-testid="stAlertContainer"] {{
  background: {panel2} !important; border: 1px solid {border}; border-radius: 14px;
}}
[data-testid="stAlert"] *, [data-testid="stAlertContainer"] * {{ color: {text} !important; }}
[data-baseweb="input"], [data-baseweb="input"] > div, [data-baseweb="base-input"],
[data-baseweb="select"] > div {{
  background: {panel} !important; color: {text} !important; border-color: {border} !important;
}}
[data-baseweb="input"] button {{ background: transparent !important; }}
[data-testid="stChatInput"], [data-testid="stChatInput"] > div {{
  background: {panel} !important; border-radius: 13px;
}}
[data-testid="stBottom"], [data-testid="stBottom"] > div {{ background: {bg} !important; }}
</style>
""", unsafe_allow_html=True)

# -------------------------- DATABASE ---------------------------------
def get_connection():
    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


@st.cache_data(ttl=60, show_spinner=False)
def get_schema():
    with closing(get_connection()) as connection:
        names = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        schema = {}
        for item in names:
            name = item["name"]
            quoted = '"' + name.replace('"', '""') + '"'
            columns = connection.execute(f"PRAGMA table_info({quoted})").fetchall()
            schema[name] = [f"{c['name']} ({c['type']})" for c in columns]
    return schema


@st.cache_data(ttl=60, show_spinner=False)
def get_overview():
    with closing(get_connection()) as connection:
        return pd.read_sql_query(
            'SELECT COUNT(*) AS students, COUNT(DISTINCT "class") AS courses, '
            'ROUND(AVG(marks),1) AS avg_marks, ROUND(AVG(attendance_pct),1) AS avg_attendance '
            'FROM student', connection
        ).iloc[0]


@st.cache_data(ttl=60, show_spinner=False)
def get_students():
    with closing(get_connection()) as connection:
        return pd.read_sql_query("SELECT * FROM student ORDER BY student_id", connection)


@st.cache_data(ttl=60, show_spinner=False)
def get_course_stats():
    with closing(get_connection()) as connection:
        return pd.read_sql_query(
            'SELECT "class" AS course, COUNT(*) AS students, ROUND(AVG(marks),1) AS average_marks, '
            'ROUND(AVG(attendance_pct),1) AS average_attendance FROM student '
            'GROUP BY "class" ORDER BY average_marks DESC', connection)


@st.cache_data(ttl=60, show_spinner=False)
def get_attendance_bands():
    with closing(get_connection()) as connection:
        return pd.read_sql_query(
            "SELECT CASE WHEN attendance_pct < 65 THEN 'Below 65%' "
            "WHEN attendance_pct < 80 THEN '65–79%' ELSE '80% and above' END AS attendance_band, "
            "COUNT(*) AS students FROM student GROUP BY attendance_band ORDER BY students DESC",
            connection)


def auto_chart(df):
    """Show a bar chart when the result is one label column + one numeric column."""
    if df is None or df.shape[1] < 2 or not 2 <= len(df) <= 30:
        return
    label, value = df.columns[0], df.columns[1]
    if pd.api.types.is_numeric_dtype(df[value]) and not pd.api.types.is_numeric_dtype(df[label]):
        st.bar_chart(df, x=label, y=value, color=accent, use_container_width=True)


def history_as_text(history):
    lines = ["QueryNova AI - chat export", "Built by Sundas Waqas", ""]
    for i, item in enumerate(history, 1):
        lines += [f"Q{i}: {item['question']}", f"A{i}: {item['answer']}", f"SQL: {item['sql']}", ""]
    return "\n".join(lines)


# ------------------------- GROQ / SQL --------------------------------
def create_sql_plan(client, question, schema_text, previous_sql="", error_text=""):
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "student_sql_plan",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "sql": {"type": "string"},
                    "assumption": {"type": "string"},
                    "followups": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["sql", "assumption", "followups"],
                "additionalProperties": False,
            },
        },
    }
    system_prompt = f"""
You are QueryNova AI, a careful and beginner-friendly SQLite data analyst.
Translate the user's question into ONE SQLite SELECT statement using only this schema:
{schema_text}
Rules:
- Return one read-only SELECT or WITH...SELECT statement only. Never write, update, delete, insert, drop, alter, PRAGMA, ATTACH, or use multiple statements.
- Use only existing table and column names.
- Quote the column name "class" with double quotes.
- For student listings use LIMIT 20 unless the user asks for a smaller limit.
- Calculate aggregates across all matching rows before limiting displayed rows.
- Use ROUND(AVG(...), 2) for averages of marks or attendance.
- Top students: marks DESC, then student_id ASC. Bottom students: marks ASC, then student_id ASC.
- For unrelated questions return an empty sql string and explain in assumption.
- Never claim to have executed SQL. Python executes it separately.
- Suggest two useful follow-up questions.
- Do not infer causation from correlations.
"""
    correction = (
        f"Previous SQL: {previous_sql}\nDatabase error: {error_text}\nFix the SQL using the schema."
        if error_text else ""
    )
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question + "\n" + correction},
        ],
        temperature=0,
        max_completion_tokens=1600,
        reasoning_effort="low",
        reasoning_format="hidden",
        response_format=response_format,
    )
    return json.loads(response.choices[0].message.content or "{}")


def execute_read_only_sql(sql):
    statement = sql.strip()
    if not statement or not statement.lower().lstrip().startswith(("select ", "select\n", "with ", "with\n")):
        raise ValueError("Only read-only SELECT statements are allowed.")
    if len(statement) > 4500:
        raise ValueError("The query is too long for this demo.")

    allowed_functions = {
        "count", "avg", "sum", "min", "max", "round", "lower", "upper", "length",
        "substr", "coalesce", "ifnull", "nullif", "abs", "total", "date", "strftime",
        "group_concat", "trim", "replace", "instr", "printf", "typeof", "like", "glob"
    }

    def only_reads(action, arg1, arg2, database, source):
        if database not in (None, "main"):
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and str(arg2 or "").lower() in allowed_functions:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    connection = get_connection()
    connection.set_authorizer(only_reads)
    started = time.monotonic()
    connection.set_progress_handler(lambda: int(time.monotonic() - started > 3), 1000)
    try:
        cursor = connection.execute(statement)
        rows = cursor.fetchmany(MAX_RESULT_ROWS + 1)
        if cursor.description is None:
            raise ValueError("The query did not return a result table.")
        names = [column[0] for column in cursor.description]
        limited = len(rows) > MAX_RESULT_ROWS
        result = pd.DataFrame([tuple(row) for row in rows[:MAX_RESULT_ROWS]], columns=names)
        return result, limited
    except sqlite3.Error as error:
        raise ValueError(f"Database rejected the query: {error}") from error
    finally:
        connection.close()


def explain_results(client, question, sql, dataframe, limited):
    preview = dataframe.head(15).to_csv(index=False)
    extra = "More rows exist than the displayed preview." if limited else "All returned rows are displayed."
    prompt = f"""
Explain actual SQL results to a learner in simple English.
Use only facts supported by the output. Do not invent calculations, people, trends, causes, or explanations.
If there are no results, say so. If truncated, mention the limitation.
Question: {question}
Executed SQL: {sql}
Result preview:
{preview}
{extra}
Answer in 2 to 5 concise sentences.
"""
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_completion_tokens=1200,
        reasoning_effort="low",
        reasoning_format="hidden",
    )
    return response.choices[0].message.content or "No explanation was generated."


# --------------------------- REPORTS ---------------------------------
def make_pdf_report(question, answer, sql, dataframe):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Preformatted
    except ImportError as exc:
        raise RuntimeError("PDF export needs ReportLab. Run: pip install reportlab") from exc

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=0.55*inch,
                            leftMargin=0.55*inch, topMargin=0.55*inch, bottomMargin=0.55*inch)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Brand", parent=styles["Title"], textColor=colors.HexColor(PDF_BRAND)))
    story = [
        Paragraph("QueryNova AI", styles["Brand"]),
        Paragraph("Intelligent Data Assistant — Analysis Report", styles["Heading2"]),
        Paragraph("Built by Sundas Waqas", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Question", styles["Heading3"]),
        Paragraph(str(question).replace("&", "&amp;").replace("<", "&lt;"), styles["BodyText"]),
        Spacer(1, 8),
        Paragraph("AI explanation", styles["Heading3"]),
        Paragraph(str(answer).replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br/>"), styles["BodyText"]),
        Spacer(1, 8),
        Paragraph("Executed SQL (read-only)", styles["Heading3"]),
        Preformatted(sql, styles["Code"]),
        Spacer(1, 8),
        Paragraph("Result preview", styles["Heading3"]),
    ]
    rows = [list(dataframe.columns)] + dataframe.head(25).astype(str).values.tolist()
    if len(rows[0]) > 6:
        rows = [rows[0][:6]] + [r[:6] for r in rows[1:]]
    table = Table(rows, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(PDF_BRAND)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CFE0E2")),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EAF4F5")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


# ---------------------------- APP ------------------------------------
if not DB_PATH.exists():
    st.error(f"Database file not found: {DB_PATH.name}. Keep student.db beside this Python file.")
    st.stop()

st.markdown("""
<div class="hero">
  <div class="hero-kicker">YOUR INTELLIGENT DATA WORKSPACE</div>
  <div class="hero-title">✨ QueryNova AI</div>
  <div class="hero-sub">Ask your data in plain English. Explore insights. Turn answers into reports.</div>
  <div class="hero-byline">✦ Built by Sundas Waqas</div>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### Agent control center")
    api_key = st.text_input(
        "Groq API Key",
        value=os.getenv("GROQ_API_KEY", ""),
        type="password",
        help="Your key stays in this local app session. Never share it in screenshots."
    )
    st.caption(f"Model: {MODEL_NAME}")
    st.success("Database connection: Read-only")
    st.caption("Use only databases you are authorized to access.")
    st.metric("Questions asked", len(st.session_state.get("history", [])))
    if st.session_state.get("history"):
        st.download_button(
            "⬇️ Export chat (.txt)", history_as_text(st.session_state.history),
            file_name="querynova_chat.txt", mime="text/plain", use_container_width=True,
        )
    if st.button("Clear chat history", use_container_width=True):
        st.session_state.history = []
        st.session_state.last_result = None
        st.rerun()

if "history" not in st.session_state:
    st.session_state.history = []
if "pending_question" not in st.session_state:
    st.session_state.pending_question = ""
if "last_result" not in st.session_state:
    st.session_state.last_result = None

try:
    metrics = get_overview()
except Exception as error:
    st.error(f"Could not read the student database: {error}")
    st.stop()

st.markdown("### Workspace overview")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Student records", f"{int(metrics['students']):,}", help="Number of records in student table")
c2.metric("Courses", int(metrics["courses"]))
c3.metric("Average marks", f"{metrics['avg_marks']}/100")
c4.metric("Average attendance", f"{metrics['avg_attendance']}%")

ask_tab, insights_tab, explorer_tab, guide_tab = st.tabs([
    "💬 Ask QueryNova", "📈 AI Insights", "🗂️ Database Explorer", "🛡️ About & Safety"
])

with ask_tab:
    st.subheader("Ask your database")
    st.caption("Ask in English or Roman Urdu. QueryNova generates SQL, checks it, and runs it read-only.")
    b1, b2, b3, b4 = st.columns(4)
    if b1.button("🏆 Top 5 students", use_container_width=True):
        st.session_state.pending_question = "Show the top 5 students by marks"
    if b2.button("📚 Course averages", use_container_width=True):
        st.session_state.pending_question = "Compare average marks by class"
    if b3.button("📅 Low attendance", use_container_width=True):
        st.session_state.pending_question = "Which 10 students have the lowest attendance?"
    if b4.button("🎯 Attendance vs marks", use_container_width=True):
        st.session_state.pending_question = "Show average marks for each class with average attendance"

    if not st.session_state.history:
        st.info("No questions yet. Tap a shortcut above or type your own question below.")

    last_index = len(st.session_state.history) - 1
    for idx, item in enumerate(st.session_state.history):
        with st.chat_message("user"):
            st.markdown(item["question"])
        with st.chat_message("assistant"):
            st.markdown(item["answer"])
            with st.expander("View SQL and result evidence", expanded=(idx == last_index)):
                st.code(item["sql"], language="sql")
                st.dataframe(pd.DataFrame(item["rows"]), hide_index=True, use_container_width=True)

    typed_question = st.chat_input("e.g. Who has the highest marks?")
    question = st.session_state.pending_question or typed_question
    st.session_state.pending_question = ""

    succeeded = False
    if question:
        if not api_key:
            st.warning("Add your Groq API key in the sidebar.")
        else:
            try:
                started_at = time.monotonic()
                client = Groq(api_key=api_key)
                schema = get_schema()
                schema_text = "\n".join(f"{table}: {', '.join(columns)}" for table, columns in schema.items())
                with st.status("QueryNova is analysing your question...", expanded=True) as status:
                    st.write("Reading database schema")
                    plan = create_sql_plan(client, question, schema_text)
                    sql = plan.get("sql", "").strip().rstrip(";")
                    if not sql:
                        raise ValueError(plan.get("assumption", "Please ask a question about this database."))
                    st.write("Checking and executing read-only SQL")
                    try:
                        dataframe, limited = execute_read_only_sql(sql)
                    except ValueError as first_error:
                        if not str(first_error).startswith("Database rejected the query:"):
                            raise
                        corrected = create_sql_plan(client, question, schema_text, sql, str(first_error))
                        sql = corrected.get("sql", "").strip().rstrip(";")
                        dataframe, limited = execute_read_only_sql(sql)
                        plan = corrected
                    st.write("Preparing an explanation from the actual results")
                    answer = explain_results(client, question, sql, dataframe, limited)
                    status.update(label="Analysis complete", state="complete", expanded=False)

                st.session_state.last_result = {
                    "question": question, "answer": answer, "sql": sql,
                    "dataframe": dataframe, "limited": limited,
                    "followups": plan.get("followups", []),
                    "seconds": time.monotonic() - started_at,
                }
                st.session_state.history.append({
                    "question": question, "answer": answer, "sql": sql,
                    "rows": dataframe.to_dict(orient="records"),
                })
                succeeded = True
            except Exception as error:
                st.error(f"Could not complete the question: {error}")
                st.caption("Check the Groq key, database file, and network connection.")
    if succeeded:
        st.rerun()

    result = st.session_state.last_result
    if result:
        st.divider()
        st.markdown("#### Latest result")
        st.caption(f"Answered in {result['seconds']:.1f}s · {len(result['dataframe'])} row(s)")
        auto_chart(result["dataframe"])
        if result["limited"]:
            st.warning(f"Showing the first {MAX_RESULT_ROWS} rows only.")
        followups = result["followups"][:2]
        if followups:
            st.caption("Suggested next questions")
            fcols = st.columns(len(followups))
            for i, suggestion in enumerate(followups):
                if fcols[i].button(f"💡 {suggestion}", key=f"followup_{len(st.session_state.history)}_{i}",
                                   use_container_width=True):
                    st.session_state.pending_question = suggestion
                    st.rerun()
        csv_bytes = result["dataframe"].to_csv(index=False).encode("utf-8-sig")
        d1, d2 = st.columns(2)
        d1.download_button(
            "⬇️ Download CSV", csv_bytes,
            file_name="querynova_results.csv", mime="text/csv", use_container_width=True
        )
        try:
            pdf_bytes = make_pdf_report(
                result["question"], result["answer"], result["sql"], result["dataframe"]
            )
            d2.download_button(
                "📄 Download branded PDF report", pdf_bytes,
                file_name="querynova_report.pdf", mime="application/pdf", use_container_width=True
            )
        except RuntimeError as error:
            d2.info(str(error))

with insights_tab:
    st.subheader("Database insights")
    st.caption("These charts are calculated directly from the SQLite database.")
    by_course = get_course_stats()
    attendance = get_attendance_bands()
    students_df = get_students()

    if not by_course.empty:
        best = by_course.iloc[0]
        weakest_att = by_course.sort_values("average_attendance").iloc[0]
        k1, k2 = st.columns(2)
        k1.metric("Highest average marks", f"{best['course']}", f"{best['average_marks']}/100")
        k2.metric("Lowest average attendance", f"{weakest_att['course']}", f"{weakest_att['average_attendance']}%",
                  delta_color="inverse")

    left, right = st.columns(2)
    with left:
        st.markdown("#### Average marks by course")
        st.bar_chart(by_course, x="course", y="average_marks", color=accent, use_container_width=True)
    with right:
        st.markdown("#### Attendance distribution")
        st.bar_chart(attendance, x="attendance_band", y="students", color=accent2, use_container_width=True)

    if {"attendance_pct", "marks"}.issubset(students_df.columns):
        st.markdown("#### Attendance vs marks (each dot is a student)")
        st.scatter_chart(students_df, x="attendance_pct", y="marks", color=accent, use_container_width=True)

    st.markdown("#### Course performance table")
    st.dataframe(by_course, hide_index=True, use_container_width=True)
    st.caption("Charts summarize the available classroom records; they do not establish causes or predict future performance.")

with explorer_tab:
    st.subheader("Explore your database")
    table = get_students()
    f1, f2 = st.columns([1, 2])
    if "class" in table.columns:
        selected = f1.selectbox("Filter by course", ["All courses"] + sorted(table["class"].dropna().unique().tolist()))
        visible = table if selected == "All courses" else table[table["class"] == selected]
    else:
        visible = table
    search = f2.text_input("Search any column", placeholder="name, id, course...")
    if search:
        mask = visible.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
        visible = visible[mask]
    st.caption(f"{len(visible):,} records shown")
    st.dataframe(visible, hide_index=True, use_container_width=True, height=420)
    st.download_button(
        "⬇️ Export visible database rows",
        visible.to_csv(index=False).encode("utf-8-sig"),
        file_name="querynova_database_export.csv",
        mime="text/csv",
    )
    with st.expander("Database schema"):
        for table_name, columns in get_schema().items():
            st.markdown(f"**{table_name}**")
            st.write(", ".join(columns))

with guide_tab:
    st.subheader("How QueryNova AI works")
    st.markdown("**Your question → Database schema → AI-generated SQL → Safety checks → SQLite → Verified results → AI explanation**")
    st.info("The AI proposes a query. Python validates and executes it against a read-only SQLite connection.")
    st.markdown("### Privacy and safety")
    st.markdown(
        "- The database is opened in read-only mode.\n"
        "- Only SELECT / WITH queries are accepted by the app's SQL authorizer.\n"
        "- Results are limited to a 50-row preview.\n"
        "- Keep API keys private and never include them in screenshots.\n"
        "- Use only data you are authorized to access."
    )
    st.markdown("### Product details")
    st.markdown("**QueryNova AI**  \nAsk Data. Discover Intelligence.")

st.markdown(
    "<div class='qn-footer'>"
    "<strong>QueryNova AI</strong> &nbsp;·&nbsp; Ask Data. Discover Intelligence.<br>"
    "A smarter way to explore your data."
    "</div>",
    unsafe_allow_html=True,
)
