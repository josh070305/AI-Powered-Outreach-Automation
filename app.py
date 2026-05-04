"""Streamlit entry point for the AI-powered outreach automation tool."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import analytics
import db
import email_generator
import email_verifier
import enrichment
import exports
import lead_scoring
import sender


SAMPLE_CSV = Path(__file__).with_name("sample_leads.csv")
NAV_ITEMS = ["GTM Console", "Upload Leads", "Lead Scoring", "Generate Emails", "Review & Approve", "Exports", "Analytics"]


def setup_state() -> None:
    defaults = {
        "last_import_count": 0,
        "last_enrichment_results": [],
        "last_generated_count": 0,
        "last_send_results": [],
        "workspace": "Default Team",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def current_owner() -> str:
    return st.session_state.get("workspace", "Default Team").strip() or "Default Team"


def apply_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --bg: #f7f8fb;
            --panel: #ffffff;
            --ink: #172033;
            --muted: #647084;
            --line: #dfe4ec;
            --blue: #246bfe;
            --green: #0f9f6e;
            --amber: #b7791f;
            --red: #d92d20;
        }
        .stApp {
            background:
                radial-gradient(circle at top left, rgba(36, 107, 254, 0.08), transparent 30rem),
                linear-gradient(180deg, #fbfcff 0%, var(--bg) 100%);
            color: var(--ink);
        }
        [data-testid="stSidebar"] {
            background: #101828;
            border-right: 1px solid rgba(255,255,255,0.08);
        }
        [data-testid="stSidebar"] * {
            color: #eef4ff !important;
        }
        [data-testid="stSidebar"] .stRadio label {
            background: rgba(255,255,255,0.04);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 8px;
            padding: 0.55rem 0.7rem;
            margin-bottom: 0.35rem;
        }
        .hero {
            padding: 1.35rem 1.45rem;
            border: 1px solid var(--line);
            border-radius: 8px;
            background: linear-gradient(135deg, #ffffff 0%, #f1f6ff 55%, #eefaf5 100%);
            box-shadow: 0 10px 28px rgba(16, 24, 40, 0.06);
            margin-bottom: 1rem;
        }
        .eyebrow {
            color: var(--blue);
            font-weight: 700;
            text-transform: uppercase;
            font-size: 0.76rem;
            letter-spacing: 0;
            margin-bottom: 0.35rem;
        }
        .hero h1 {
            font-size: 2rem;
            line-height: 1.15;
            margin: 0 0 0.45rem 0;
            letter-spacing: 0;
        }
        .hero p {
            color: var(--muted);
            max-width: 58rem;
            margin: 0;
            font-size: 1rem;
        }
        .section-title {
            font-size: 1.1rem;
            font-weight: 750;
            margin: 1.1rem 0 0.45rem 0;
        }
        .hint {
            color: var(--muted);
            font-size: 0.92rem;
            margin-top: -0.2rem;
            margin-bottom: 0.75rem;
        }
        .kpi {
            border: 1px solid var(--line);
            background: rgba(255,255,255,0.92);
            border-radius: 8px;
            padding: 0.95rem 1rem;
            box-shadow: 0 8px 20px rgba(16, 24, 40, 0.045);
        }
        .kpi-label {
            color: var(--muted);
            font-size: 0.78rem;
            font-weight: 650;
            text-transform: uppercase;
            letter-spacing: 0;
        }
        .kpi-value {
            color: var(--ink);
            font-size: 1.7rem;
            font-weight: 800;
            line-height: 1.15;
            margin-top: 0.25rem;
        }
        .status {
            display: inline-block;
            border-radius: 999px;
            padding: 0.18rem 0.55rem;
            font-size: 0.74rem;
            font-weight: 750;
            border: 1px solid transparent;
            text-transform: uppercase;
        }
        .status-draft { background: #eef4ff; color: #246bfe; border-color: #cbdcff; }
        .status-approved { background: #e9f8f1; color: #087456; border-color: #b7ead4; }
        .status-rejected { background: #fff0ed; color: #b42318; border-color: #ffd1ca; }
        .status-sent { background: #f8f1ff; color: #6941c6; border-color: #dec9ff; }
        .email-card {
            border: 1px solid var(--line);
            border-radius: 8px;
            background: var(--panel);
            padding: 1rem 1.05rem;
            box-shadow: 0 8px 22px rgba(16, 24, 40, 0.05);
            margin-bottom: 0.8rem;
        }
        .lead-name {
            font-size: 1.05rem;
            font-weight: 800;
            margin-top: 0.35rem;
        }
        .lead-meta {
            color: var(--muted);
            font-size: 0.9rem;
            margin-bottom: 0.7rem;
        }
        .workflow {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.65rem;
            margin-bottom: 1rem;
        }
        .workflow-step {
            border: 1px solid var(--line);
            background: #ffffff;
            border-radius: 8px;
            padding: 0.75rem;
        }
        .workflow-step strong {
            display: block;
            font-size: 0.9rem;
        }
        .workflow-step span {
            color: var(--muted);
            font-size: 0.8rem;
        }
        @media (max-width: 900px) {
            .workflow { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .hero h1 { font-size: 1.55rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def query_value(name: str) -> str | None:
    value = st.query_params.get(name)
    if isinstance(value, list):
        return value[0] if value else None
    return value


def handle_tracking_request() -> None:
    track = query_value("track")
    email_id = query_value("email_id")
    if track not in {"open", "click"} or not email_id:
        return

    try:
        db.log_event(int(email_id), track, {"source": "streamlit_query_param"})
        st.success(f"Tracked {track} event for email #{email_id}.")
    except Exception as exc:
        st.error(f"Could not track event: {exc}")


def render_shell(page: str) -> None:
    st.markdown(
        f"""
        <div class="hero">
            <div class="eyebrow">Outbound Operations Workspace</div>
            <h1>AI Outreach Automation</h1>
            <p>
                A human-in-the-loop workflow for lead upload, enrichment, AI-personalized
                outbound, SendGrid delivery, and funnel analytics.
            </p>
        </div>
        <div class="workflow">
            <div class="workflow-step"><strong>1. Import</strong><span>CSV lead intake</span></div>
            <div class="workflow-step"><strong>2. Score</strong><span>Prioritize best-fit accounts</span></div>
            <div class="workflow-step"><strong>3. Activate</strong><span>Generate, approve, send</span></div>
            <div class="workflow-step"><strong>4. Measure</strong><span>Find funnel bottlenecks</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(f"Current workspace: {page}")


def render_section(title: str, hint: str | None = None) -> None:
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    if hint:
        st.markdown(f'<div class="hint">{hint}</div>', unsafe_allow_html=True)


def render_kpi(label: str, value: str | int | float) -> None:
    st.markdown(
        f"""
        <div class="kpi">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    safe_status = status.lower()
    return f'<span class="status status-{safe_status}">{safe_status}</span>'


def dataframe_from_leads(leads: list[dict]) -> pd.DataFrame:
    if not leads:
        return pd.DataFrame(columns=["id", "name", "company", "role", "linkedin_url", "email", "enriched"])
    return pd.DataFrame(leads)


def upload_page() -> None:
    render_section("Upload Leads", "Start with a CSV, preview it, then import into SQLite.")
    left, right = st.columns([1.1, 1])
    with left:
        uploaded_file = st.file_uploader("Upload a CSV", type=["csv"])
    with right:
        st.write("")
        load_sample = st.button("Load Sample CSV", use_container_width=True)

    df = None
    if uploaded_file:
        df = pd.read_csv(uploaded_file)
    elif load_sample:
        df = pd.read_csv(SAMPLE_CSV)

    if df is not None:
        render_section("CSV Preview")
        st.dataframe(df, use_container_width=True, hide_index=True)
        if st.button("Import Leads", type="primary", use_container_width=True):
            try:
                count = db.insert_leads_from_df(df, current_owner())
                st.session_state.last_import_count = count
                st.success(f"Imported {count} leads.")
            except Exception as exc:
                st.error(f"Import failed: {exc}")

    leads = db.get_all_leads(current_owner())
    missing_email_count = sum(1 for lead in leads if not lead.get("email") or lead.get("email") == "not_found")
    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi("Leads in DB", len(leads))
    with k2:
        render_kpi("Missing Emails", missing_email_count)
    with k3:
        render_kpi("Last Import", st.session_state.last_import_count)

    render_section("Enrichment", "Hunter is used when configured; otherwise the free fallback guesses likely work emails.")
    enrich_col, refresh_col = st.columns(2)
    with enrich_col:
        enrich_missing = st.button("Enrich Missing Emails", type="primary", use_container_width=True)
    with refresh_col:
        refresh_all = st.button("Re-enrich All Leads", use_container_width=True)

    if enrich_missing or refresh_all:
        action = enrichment.enrich_all_leads if refresh_all else enrichment.enrich_all_unenriched_leads
        label = "Refreshing all lead enrichment..." if refresh_all else "Enriching missing emails..."
        with st.spinner(f"{label} Hunter is used when available; free fallback is always available."):
            try:
                st.session_state.last_enrichment_results = action(current_owner())
                st.success("Enrichment finished.")
            except Exception as exc:
                st.error(f"Enrichment failed: {exc}")

    if st.session_state.last_enrichment_results:
        render_section("Enrichment Results")
        results_df = pd.DataFrame(st.session_state.last_enrichment_results)
        visible_cols = [
            col
            for col in [
                "name",
                "company",
                "role",
                "email",
                "confidence",
                "confidence_reason",
                "source",
                "domain",
                "domain_verified",
                "persona",
                "seniority",
                "outreach_angle",
                "error",
            ]
            if col in results_df
        ]
        st.dataframe(results_df[visible_cols], use_container_width=True, hide_index=True)

        with st.expander("View alternate email candidates"):
            candidate_rows = []
            for result in st.session_state.last_enrichment_results:
                for candidate in result.get("candidates", [])[:5]:
                    candidate_rows.append(
                        {
                            "name": result.get("name"),
                            "company": result.get("company"),
                            "candidate": candidate,
                            "domain": result.get("domain"),
                        }
                    )
            st.dataframe(pd.DataFrame(candidate_rows), use_container_width=True, hide_index=True)

    render_section("Lead Database")
    st.dataframe(dataframe_from_leads(db.get_all_leads(current_owner())), use_container_width=True, hide_index=True)


def lead_scoring_page() -> None:
    render_section("Lead Scoring", "Rank leads by persona fit, seniority, reachability, and medical imaging relevance.")
    left, right = st.columns([1, 1])
    with left:
        if st.button("Score All Leads", type="primary", use_container_width=True):
            count = lead_scoring.score_all_leads(current_owner())
            st.success(f"Scored {count} leads.")
    with right:
        if st.button("Re-enrich + Re-score", use_container_width=True):
            with st.spinner("Refreshing enrichment and lead scores..."):
                enrichment.enrich_all_leads(current_owner())
                count = lead_scoring.score_all_leads(current_owner())
            st.success(f"Updated enrichment and scored {count} leads.")

    verify_col, _ = st.columns([1, 1])
    with verify_col:
        if st.button("Verify Emails", use_container_width=True):
            count = email_verifier.verify_all_leads(current_owner())
            st.success(f"Verified {count} emails with free checks.")

    scored_df = lead_scoring.get_scored_leads_df(current_owner())
    tier1 = int((scored_df.get("segment") == "Tier 1").sum()) if not scored_df.empty and "segment" in scored_df else 0
    avg_score = round(float(scored_df["lead_score"].fillna(0).mean()), 1) if "lead_score" in scored_df else 0
    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi("Scored Leads", len(scored_df))
    with c2:
        render_kpi("Tier 1 Leads", tier1)
    with c3:
        render_kpi("Avg Score", avg_score)

    render_section("Prioritized Sales Queue")
    st.dataframe(scored_df, use_container_width=True, hide_index=True)

    if not scored_df.empty and "segment" in scored_df:
        render_section("Segment Mix")
        segment_df = scored_df.groupby("segment", dropna=False).size().reset_index(name="count")
        fig = px.bar(
            segment_df,
            x="segment",
            y="count",
            color="segment",
            color_discrete_sequence=["#246bfe", "#0f9f6e", "#b7791f", "#7c3aed"],
        )
        fig.update_layout(showlegend=False, height=330, margin=dict(l=20, r=20, t=20, b=20))
        st.plotly_chart(fig, use_container_width=True)


def generate_page() -> None:
    render_section("Generate Emails", "Create concise, personalized drafts with Claude or the local demo fallback.")
    leads = db.get_all_leads(current_owner())
    drafts = db.get_emails_with_leads(owner=current_owner())
    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi("Imported Leads", len(leads))
    with c2:
        render_kpi("Existing Drafts", len(drafts))
    with c3:
        render_kpi("Generated This Run", st.session_state.last_generated_count)

    render_section("Lead Queue")
    st.dataframe(dataframe_from_leads(leads), use_container_width=True, hide_index=True)

    if st.button("Generate All Emails with AI", type="primary", use_container_width=True):
        eligible = db.get_leads_without_drafts(current_owner())
        progress = st.progress(0)
        generated = 0
        with st.spinner("Generating personalized emails..."):
            for index, lead in enumerate(eligible):
                try:
                    email = email_generator.generate_email(lead)
                    db.save_email_draft(int(lead["id"]), email["subject"], email["body"], owner=current_owner())
                    generated += 1
                except Exception as exc:
                    st.warning(f"Could not generate for {lead['name']}: {exc}")
                progress.progress((index + 1) / max(len(eligible), 1))
        st.session_state.last_generated_count = generated
        st.success(f"Generated {generated} emails.")

    if st.button("Generate 3-Step Follow-up Sequences", use_container_width=True):
        with st.spinner("Generating follow-up sequences with A/B subject variants..."):
            generated = email_generator.generate_sequences_for_all_leads(current_owner())
        st.session_state.last_generated_count = generated
        st.success(f"Generated {generated} sequence emails.")

    render_section("Current Drafts")
    email_df = pd.DataFrame(db.get_emails_with_leads(owner=current_owner()))
    st.dataframe(email_df, use_container_width=True, hide_index=True)


def send_all_approved() -> None:
    approved = db.get_approved_emails(current_owner())
    results = []
    with st.spinner("Sending approved emails with SendGrid..."):
        for email in approved:
            if not email.get("to_email") or email.get("to_email") == "not_found":
                results.append({"email_id": email["email_id"], "status": "skipped", "reason": "missing email"})
                continue
            ok = sender.send_email(
                str(email["to_email"]),
                str(email["subject"]),
                str(email["body"]),
                int(email["email_id"]),
            )
            if ok:
                db.update_email_status(int(email["email_id"]), "sent")
                results.append({"email_id": email["email_id"], "status": "sent", "reason": ""})
            else:
                results.append(
                    {
                        "email_id": email["email_id"],
                        "status": "failed",
                        "reason": "SendGrid not configured or send failed",
                    }
                )
    st.session_state.last_send_results = results


def review_page() -> None:
    render_section("Review & Approve", "Human approval stays in the loop before any email leaves the system.")
    all_emails = db.get_emails_with_leads(owner=current_owner())
    approved_count = sum(1 for email in all_emails if email["status"] == "approved")
    draft_count = sum(1 for email in all_emails if email["status"] == "draft")
    sent_count = sum(1 for email in all_emails if email["status"] == "sent")
    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi("Drafts", draft_count)
    with k2:
        render_kpi("Approved", approved_count)
    with k3:
        render_kpi("Sent", sent_count)

    col1, col2 = st.columns([1, 1])
    with col1:
        status_filter = st.selectbox("Filter by status", ["All", "Draft", "Approved", "Rejected", "Sent"])
    with col2:
        st.write("")
        if st.button("Send All Approved", type="primary", use_container_width=True):
            send_all_approved()

    if st.session_state.last_send_results:
        render_section("Send Results")
        st.dataframe(pd.DataFrame(st.session_state.last_send_results), use_container_width=True, hide_index=True)

    emails = db.get_emails_with_leads(status_filter, current_owner())
    if not emails:
        st.info("No emails match this filter yet.")
        return

    render_section("Email Review Queue")
    for email in emails:
        st.markdown(
            f"""
            <div class="email-card">
                {status_badge(email["status"])}
                <div class="lead-name">{email["name"]} - {email["company"]}</div>
                <div class="lead-meta">{email["role"]} | {email["to_email"] or "No email"} | Step {email.get("sequence_step", 1)} | Variant {email.get("ab_variant", "A")} | Email #{email["email_id"]}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        subject_key = f"subject_{email['email_id']}"
        body_key = f"body_{email['email_id']}"
        subject = st.text_input("Subject", value=email["subject"], key=subject_key)
        if email.get("subject_b"):
            st.caption(f"Variant B subject: {email['subject_b']}")
        body = st.text_area("Body", value=email["body"], height=170, key=body_key)

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            if st.button("Approve", key=f"approve_{email['email_id']}", use_container_width=True):
                db.update_email_content(int(email["email_id"]), subject, body)
                db.update_email_status(int(email["email_id"]), "approved")
                st.success("Approved.")
        with c2:
            if st.button("Save Edits", key=f"save_{email['email_id']}", use_container_width=True):
                db.update_email_content(int(email["email_id"]), subject, body)
                st.success("Saved.")
        with c3:
            if st.button("Reject", key=f"reject_{email['email_id']}", use_container_width=True):
                db.update_email_status(int(email["email_id"]), "rejected")
                st.warning("Rejected.")
        with c4:
            if email["status"] == "sent" and st.button("Log Reply", key=f"reply_{email['email_id']}", use_container_width=True):
                db.log_event(int(email["email_id"]), "reply", {"source": "manual"})
                st.success("Reply logged.")
        st.divider()


def analytics_page() -> None:
    render_section("Analytics", "Monitor funnel movement from imported leads to replies.")
    if st.button("Refresh", use_container_width=True):
        st.rerun()

    rates = analytics.compute_rates()
    funnel = analytics.get_funnel_data()
    metrics = db.get_analytics()
    leads_imported = int(funnel.loc[funnel["stage"] == "Leads", "count"].iloc[0])
    generated = int(funnel.loc[funnel["stage"] == "Emails Generated", "count"].iloc[0])

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi("Leads", leads_imported)
    with c2:
        render_kpi("Generated", generated)
    with c3:
        render_kpi("Sent", metrics["sent_count"])
    with c4:
        render_kpi("Open Rate", f"{rates['open_rate']}%")
    with c5:
        render_kpi("Reply Rate", f"{rates['reply_rate']}%")

    render_section("Funnel")
    fig = px.funnel(
        funnel,
        x="count",
        y="stage",
        color="stage",
        color_discrete_sequence=["#246bfe", "#0f9f6e", "#7c3aed", "#b7791f", "#0ea5e9", "#d92d20"],
    )
    fig.update_layout(
        showlegend=False,
        height=430,
        margin=dict(l=20, r=20, t=20, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#172033"),
    )
    st.plotly_chart(fig, use_container_width=True)

    render_section("Sent Email Performance")
    st.dataframe(analytics.get_email_performance_table(), use_container_width=True, hide_index=True)


def exports_page() -> None:
    render_section("Exports", "Download handoff files for sales, CRM import, and reporting.")
    owner = current_owner()
    scored = exports.scored_leads_export(owner)
    approved = exports.approved_emails_export(owner)
    hubspot = exports.hubspot_contacts_export(owner)
    funnel = exports.analytics_export()

    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "Download Scored Leads CSV",
            exports.to_csv_bytes(scored),
            file_name="scored_leads.csv",
            mime="text/csv",
            use_container_width=True,
        )
        st.download_button(
            "Download Approved Emails CSV",
            exports.to_csv_bytes(approved),
            file_name="approved_emails.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            "Download HubSpot Contacts CSV",
            exports.to_csv_bytes(hubspot),
            file_name="hubspot_contacts.csv",
            mime="text/csv",
            use_container_width=True,
        )
        st.download_button(
            "Download Analytics CSV",
            exports.to_csv_bytes(funnel),
            file_name="analytics_funnel.csv",
            mime="text/csv",
            use_container_width=True,
        )

    render_section("HubSpot Preview")
    st.dataframe(hubspot, use_container_width=True, hide_index=True)


def gtm_console_page() -> None:
    render_section("GTM Console", "A live operating view for sales and marketing experiments.")
    summary = analytics.get_gmt_summary()
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi("Leads", summary["leads"])
    with c2:
        render_kpi("Tier 1", summary["tier1"])
    with c3:
        render_kpi("Avg Score", summary["avg_score"])
    with c4:
        render_kpi("Sent", summary["sent"])
    with c5:
        render_kpi("Replies", summary["replied"])

    render_section("Recommended Actions")
    for insight in analytics.get_bottleneck_insights():
        st.info(insight)

    left, right = st.columns([1.15, 1])
    with left:
        render_section("Funnel Health")
        funnel = analytics.get_funnel_data()
        fig = px.bar(
            funnel,
            x="stage",
            y="count",
            color="stage",
            color_discrete_sequence=["#246bfe", "#0f9f6e", "#7c3aed", "#b7791f", "#0ea5e9", "#d92d20"],
        )
        fig.update_layout(showlegend=False, height=360, margin=dict(l=20, r=20, t=20, b=20))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        render_section("Segment Distribution")
        segment_df = analytics.get_segment_distribution()
        if segment_df.empty:
            st.info("Score leads to see segment distribution.")
        else:
            fig = px.pie(
                segment_df,
                names="segment",
                values="count",
                hole=0.45,
                color_discrete_sequence=["#246bfe", "#0f9f6e", "#b7791f", "#7c3aed", "#647084"],
            )
            fig.update_layout(height=360, margin=dict(l=20, r=20, t=20, b=20))
            st.plotly_chart(fig, use_container_width=True)

    render_section("Next Best Actions")
    queue = lead_scoring.get_scored_leads_df(current_owner())
    if queue.empty:
        st.info("Import and score leads to populate the sales queue.")
    else:
        visible = [col for col in ["name", "company", "lead_score", "segment", "persona", "next_action"] if col in queue]
        st.dataframe(queue[visible].head(10), use_container_width=True, hide_index=True)


def main() -> None:
    st.set_page_config(page_title="AI Outreach Automation", layout="wide", initial_sidebar_state="expanded")
    apply_theme()
    db.init_db()
    setup_state()
    handle_tracking_request()

    st.sidebar.markdown("## AI Outreach")
    st.sidebar.caption("Lead enrichment, AI drafting, review, sending, and analytics.")
    st.sidebar.text_input("Workspace / Sales Rep", key="workspace")
    page = st.sidebar.radio("Navigation", NAV_ITEMS)
    st.sidebar.divider()
    st.sidebar.caption("AI-assisted lead workflow.")

    render_shell(page)

    if page == "GTM Console":
        gtm_console_page()
    elif page == "Upload Leads":
        upload_page()
    elif page == "Lead Scoring":
        lead_scoring_page()
    elif page == "Generate Emails":
        generate_page()
    elif page == "Review & Approve":
        review_page()
    elif page == "Exports":
        exports_page()
    else:
        analytics_page()


if __name__ == "__main__":
    main()
