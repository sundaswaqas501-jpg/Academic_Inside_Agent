import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq


load_dotenv()
st.set_page_config(page_title="DataGenie | AI SQL Agent", page_icon="🧞", layout="wide")

DB_PATH = Path(__file__).with_name("student.db")
MODEL_NAME = "openai/gpt-oss-20b"
MAX_RESULT_ROWS = 50

st.markdown("""
<style>
.block-container {max-width: 1250px; padding-top: 2rem;}
[data-testid="stMetric"] {background: rgba(91,122,255,0.075); border: 1px solid rgba(128,140,176,0.18); border-radius: 14px; padding: 14px;}
[data-testid="stChatMessage"] {border: 1px solid rgba(128,140,176,0.16); border-radius: 14px;}
</style>
""", unsafe_allow_html=True)


def get_connection():
    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def get_schema():
    with closing(get_connection()) as connection:
        names = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        schema = {}
        for item in names:
            name = item["name"]
            quoted_name = '"' + name.replace('"', '""') + '"'
            details = connection.execute(f"PRAGMA table_info({quoted_name})").fetchall()
            schema[name] = [f"{column['name']} ({column['type']})" for column in details]
    return schema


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
You are DataGenie, a beginner-friendly SQLite data analyst.
Translate the user question into ONE SQLite SELECT statement using only this schema:
{schema_text}
Rules:
- Return a single read-only SELECT or WITH...SELECT statement. Never produce write operations, PRAGMA, ATTACH, or multiple statements.
- Use only existing table and column names, never invent columns.
- Put double quotes around the column name "class" when it appears.
- For student-level listings add LIMIT 20 unless the user requests a smaller limit.
- For summaries, compute aggregates across ALL matching rows before applying any display limit.
- Use ROUND(AVG(...), 2) when averaging marks or attendance.
- For top students order by marks DESC, then student_id ASC.
- For bottom students order by marks ASC, then student_id ASC.
- If the question is not about this database, use an empty sql string and explain briefly in assumption.
- Never pretend to have run a query. Python will execute your SQL separately.
- Give two short follow-up questions related to available data.
- Make no claims about causation from correlations.
"""
    correction = f"Previous SQL: {previous_sql}\nDatabase error: {error_text}\nFix the SQL using the schema." if error_text else ""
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
        raise ValueError("The query is too long for this classroom demo.")

    allowed_functions = {
        "count", "avg", "sum", "min", "max", "round", "lower", "upper", "length", "substr",
        "coalesce", "ifnull", "nullif", "abs", "total", "date", "strftime", "group_concat",
        "trim", "replace", "instr", "printf", "typeof", "like", "glob", "min", "max"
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
        column_names = [column[0] for column in cursor.description]
        limited = len(rows) > MAX_RESULT_ROWS
        dataframe = pd.DataFrame([tuple(row) for row in rows[:MAX_RESULT_ROWS]], columns=column_names)
        return dataframe, limited
    except sqlite3.Error as error:
        raise ValueError(f"Database rejected the query: {error}") from error
    finally:
        connection.close()


def explain_results(client, question, sql, dataframe, limited):
    preview = dataframe.head(15).to_csv(index=False)
    extra = "More rows exist than the displayed preview." if limited else "All returned rows are displayed."
    prompt = f"""
You are a helpful teacher explaining actual SQL results to beginner students in simple English.
Explain what the table shows. Use only facts explicitly supported by the SQL output.
Do not invent calculations, people, trends, explanations, or causal relationships.
If there are no results, say that no matching records were found.
If the result is truncated, state the limitation.
User question: {question}
Executed SQL: {sql}
Result preview (CSV):
{preview}
{extra}
Give a concise answer of 2 to 5 sentences.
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


st.title("🧞 DataGenie")
st.caption("AI SQL Agent | Ask questions, inspect the generated SQL, and verify the real database results")

if not DB_PATH.exists():
    st.error("student.db was not found. Run: python sqllite_d3.py")
    st.stop()

with st.sidebar:
    st.header("Agent Control Center")
    api_key = st.text_input("Groq API Key", value=os.getenv("GROQ_API_KEY", ""), type="password")
    st.caption(f"Model: {MODEL_NAME}")
    st.success("Database access: Read-only")
    st.info("Educational synthetic records only. Never submit a production database without permission.")
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.history = []
        st.session_state.pending_question = ""
        st.rerun()

with closing(get_connection()) as connection:
    metrics = pd.read_sql_query(
        'SELECT COUNT(*) AS students, COUNT(DISTINCT "class") AS courses, ROUND(AVG(marks), 1) AS avg_marks, ROUND(AVG(attendance_pct), 1) AS avg_attendance FROM student',
        connection,
    ).iloc[0]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Student records", int(metrics["students"]), border=True)
m2.metric("Courses", int(metrics["courses"]), border=True)
m3.metric("Average marks", f"{metrics['avg_marks']}/100", border=True)
m4.metric("Average attendance", f"{metrics['avg_attendance']}%", border=True)

ask_tab, data_tab, concept_tab = st.tabs(["🧠 Ask DataGenie", "📊 Explore Database", "🛡️ How the Agent Works"])

if "history" not in st.session_state:
    st.session_state.history = []
if "pending_question" not in st.session_state:
    st.session_state.pending_question = ""

with ask_tab:
    st.subheader("Ask a question in English or Roman Urdu")
    st.caption("Try: Who has the highest marks? | Class wise average marks batao | Show students with attendance below 65%")
    e1, e2, e3 = st.columns(3)
    if e1.button("🏆 Top performers", use_container_width=True):
        st.session_state.pending_question = "Show the top 5 students by marks"
    if e2.button("📚 Course comparison", use_container_width=True):
        st.session_state.pending_question = "Compare average marks by class"
    if e3.button("📅 Attendance check", use_container_width=True):
        st.session_state.pending_question = "Which 10 students have the lowest attendance?"

    for message in st.session_state.history:
        with st.chat_message("user"):
            st.markdown(message["question"])
        with st.chat_message("assistant"):
            st.markdown(message["answer"])
            with st.expander("See generated SQL and database evidence"):
                st.code(message["sql"], language="sql")
                st.dataframe(pd.DataFrame(message["rows"]), hide_index=True, width="stretch")

    typed_question = st.chat_input("Ask a question about the students...")
    question = st.session_state.pending_question or typed_question
    st.session_state.pending_question = ""

    if question:
        if not api_key:
            st.warning("Add your Groq API Key in the sidebar first.")
        else:
            try:
                client = Groq(api_key=api_key)
                schema = get_schema()
                schema_text = "\n".join(f"{table}: {', '.join(columns)}" for table, columns in schema.items())
                with st.status("DataGenie is working", expanded=True) as status:
                    st.write("1. Reading the database schema")
                    plan = create_sql_plan(client, question, schema_text)
                    sql = plan.get("sql", "").strip()
                    if not sql:
                        raise ValueError(plan.get("assumption", "Please ask about the student database."))
                    st.write("2. SQL proposed by the model")
                    st.code(sql, language="sql")
                    st.write("3. Checking permissions and executing a read-only database query")
                    try:
                        dataframe, limited = execute_read_only_sql(sql)
                    except ValueError as first_error:
                        if not str(first_error).startswith("Database rejected the query:"):
                            raise
                        st.write("4. Database returned a SQL error. Asking the agent to correct it once")
                        corrected = create_sql_plan(client, question, schema_text, sql, str(first_error))
                        sql = corrected.get("sql", "").strip()
                        st.code(sql, language="sql")
                        dataframe, limited = execute_read_only_sql(sql)
                        plan = corrected
                    st.write(f"4. Database returned {len(dataframe)} displayed rows")
                    st.write("5. Explaining the real database output")
                    explanation = explain_results(client, question, sql, dataframe, limited)
                    status.update(label="Database research completed", state="complete", expanded=False)

                with st.chat_message("user"):
                    st.markdown(question)
                with st.chat_message("assistant"):
                    st.markdown(explanation)

                st.subheader("Database evidence")
                st.dataframe(dataframe, hide_index=True, width="stretch")
                if limited:
                    st.warning(f"Preview limited to {MAX_RESULT_ROWS} rows. Add filters or aggregates for a smaller result.")
                with st.expander("View generated SQL and agent actions", expanded=True):
                    st.code(sql, language="sql")
                    if plan.get("assumption"):
                        st.caption(f"Assumption: {plan['assumption']}")
                    st.write("Executed against: student.db / student table / SQLite read-only connection")
                if not dataframe.empty:
                    st.download_button(
                        "⬇️ Download result CSV",
                        dataframe.to_csv(index=False).encode("utf-8"),
                        file_name="datagenie_result.csv",
                        mime="text/csv",
                    )
                if plan.get("followups"):
                    st.caption("Try next: " + " | ".join(plan["followups"][:2]))
                st.session_state.history.append({
                    "question": question,
                    "answer": explanation,
                    "sql": sql,
                    "rows": dataframe.to_dict(orient="records"),
                })
            except Exception as error:
                st.error(f"Could not complete the question: {error}")
                st.caption("Try a shorter question. Make sure the database and Groq API key are available.")

with data_tab:
    left, right = st.columns([1.3, 1])
    with closing(get_connection()) as connection:
        table = pd.read_sql_query('SELECT * FROM student ORDER BY student_id', connection)
        comparison = pd.read_sql_query(
            'SELECT "class" AS course, COUNT(*) AS students, ROUND(AVG(marks), 1) AS average_marks FROM student GROUP BY "class" ORDER BY average_marks DESC',
            connection,
        )
    with left:
        st.subheader("Student Explorer")
        selected_class = st.selectbox("Filter by course", ["All courses"] + sorted(table["class"].unique().tolist()))
        visible = table if selected_class == "All courses" else table[table["class"] == selected_class]
        st.dataframe(visible, hide_index=True, width="stretch", height=360)
    with right:
        st.subheader("Course averages")
        st.bar_chart(comparison, x="course", y="average_marks", height=300)
        st.caption("These are synthetic classroom records, not actual student performance data.")
    with st.expander("Inspect database schema"):
        for table_name, columns in get_schema().items():
            st.write(f"**{table_name}**: {', '.join(columns)}")

with concept_tab:
    st.subheader("How your second AI Agent works")
    st.markdown("**Question → Database schema → AI-generated SQL → Python safety checks → SQLite → Results → AI explanation**")
    st.info("The AI proposes SQL, but Python decides whether it can run. The database is opened in read-only mode.")
    st.markdown("**This is not training a new AI model.** We are connecting an existing language model to a database tool.")
    st.markdown("**More advanced versions:** authorized MySQL/PostgreSQL connections, permission-aware access, dashboards, audit logs, evaluation, and human approval for high-risk actions.")
    st.warning("Read-only is a useful defense, not a complete data-security policy. Only approved databases and authorized users should be connected in real applications.")
