"""Vistas sin SQL: cada operación utiliza servicios de aplicación autorizados."""

import json
import hashlib
from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st

from gsreview.application.csv_import import MAX_FILE_SIZE, validate_csv
from gsreview.domain.rules import (
    STATUSES,
    RELEVANCE,
    FOLLOW_UP,
    ReviewInput,
    NOTICE,
    ValidationError,
)
from gsreview.presentation import theme
from gsreview.presentation.charts import series

NAV = (
    "Inicio",
    "Bandeja de revisión",
    "Vista espacial",
    "Prismas",
    "Calidad de datos",
    "Reportes",
    "Asistente",
    "Usuarios",
    "Auditoría",
    "Copias de seguridad",
    "Mi perfil",
)


# --------------------------------------------------------------------------------------------
# Helpers de presentación
# --------------------------------------------------------------------------------------------


def _head(label, status="Datos verificados"):
    """Inyecta el tema y pinta las migas de pan de la página."""
    theme.inject_css()
    theme.html(theme.page_head(label, status=status))


def _section(title, hint=""):
    tail = f"<span>{escape(hint)}</span>" if hint else ""
    theme.html(f'<div class="gx-section"><h3>{escape(title)}</h3>{tail}</div>')


def _stats(items):
    """Franja de estadísticas: (etiqueta, valor, tono)."""
    cells = "".join(
        f'<div class="gx-stat gx-{tone}"><span>{escape(label)}</span><b>{escape(str(value))}</b></div>'
        for label, value, tone in items
    )
    theme.html(f'<div class="gx-strip">{cells}</div>')


def _go(page):
    st.session_state.current_page = page
    st.rerun()


def _stepper(steps):
    cells = []
    for number, (title, detail, state) in enumerate(steps, 1):
        mark = "✓" if state == "done" else str(number)
        cells.append(
            f'<div class="gx-step gx-{state}"><i>{mark}</i>'
            f"<b>{escape(title)}</b><span>{escape(detail)}</span></div>"
        )
    theme.html(
        '<div class="gx-card"><div class="gx-section"><h3>Ruta de revisión</h3>'
        "<span>Del dato crudo al reporte</span></div>"
        f'<div class="gx-stepper">{"".join(cells)}</div></div>'
    )


def _attention(items):
    """Lista "Requiere tu atención": (icono, título, detalle, badge, tono, enlace, página)."""
    with st.container(key="gx_attention"):
        _section("Requiere tu atención", "Acciones sugeridas")
        for i, (icon, title, hint, label, tone, link, page) in enumerate(items):
            with st.container(key=f"gx_row_{i}"):
                left, right = st.columns([4, 1.4], vertical_alignment="center")
                theme.html(
                    f'<div class="gx-row"><div class="gx-row-icon">{escape(icon)}</div>'
                    f'<div class="gx-row-text"><b>{escape(title)}</b><span>{escape(hint)}</span></div>'
                    f"{theme.badge(label, tone)}</div>",
                    target=left,
                )
                if right.button(link, key=f"gx_go_{i}", type="tertiary"):
                    _go(page)


def _tone(action):
    text = str(action).lower()
    if any(word in text for word in ("fail", "denied", "lock", "revoke", "reset")):
        return "warn"
    if any(word in text for word in ("login", "create", "save", "export")):
        return "ok"
    return "info"


# --------------------------------------------------------------------------------------------
# Login (sin cambios funcionales; usa login_theme)
# --------------------------------------------------------------------------------------------


def login(c):
    import hmac
    import os

    from gsreview.presentation.login_theme import header_html, hero_html, login_css

    brand = c.brand["name"]
    needs_setup = c.store.user_count() == 0
    setup_key = os.environ.get("GEOSLOPE_SETUP_KEY", "")
    # Solo para iterar el diseño: GEOSLOPE_UI_PREVIEW=1 muestra los formularios sin la clave.
    # El backend sigue validando la clave real al crear el administrador.
    preview = os.environ.get("GEOSLOPE_UI_PREVIEW") == "1"

    def key_is_valid(value):
        return bool(setup_key) and hmac.compare_digest(value.encode(), setup_key.encode())

    # El valor del widget ya está en session_state al inicio de cada ejecución,
    # así el encabezado correcto se pinta antes de dibujar los campos.
    key_ok = preview or key_is_valid(st.session_state.get("setup_key", ""))

    if "challenge" in st.session_state:
        enroll = st.session_state.auth_stage == "enroll"
        title = "Configura el segundo factor" if enroll else "Verifica tu identidad"
        subtitle = (
            "Escanea el QR con tu autenticador. La verificación funciona sin internet."
            if enroll
            else "Introduce el código de tu autenticador para terminar de ingresar."
        )
    elif needs_setup:
        title = "Crea el administrador" if key_ok else "Activa tu instalación"
        subtitle = (
            "Configura tu cuenta y registra el segundo factor para empezar."
            if key_ok
            else "Introduce la clave de instalación para continuar."
        )
    else:
        title, subtitle = (
            "Bienvenido",
            "Ingresa con tu usuario y contraseña para acceder a la plataforma.",
        )

    with st.container(key="gs_login_root"):
        st.markdown(login_css(), unsafe_allow_html=True)
        hero, panel = st.columns([3, 2], gap="small")
        with hero:
            st.markdown(hero_html(), unsafe_allow_html=True)
        with panel, st.container(key="gs_login_card"):
            st.markdown(header_html(brand, title, subtitle), unsafe_allow_html=True)
            if needs_setup:
                entered_key = st.text_input(
                    "Clave de instalación",
                    type="password",
                    key="setup_key",
                    placeholder="Clave entregada con la instalación",
                )
                if not (preview or key_is_valid(entered_key)):
                    if entered_key:
                        st.error(
                            "Clave incorrecta. Verifica que sea la clave entregada con la instalación "
                            "(distingue mayúsculas y minúsculas) o pídela a quien instaló el sistema."
                        )
                    return

                with st.form("bootstrap"):
                    username = st.text_input(
                        "Usuario", key="setup_username", placeholder="Ej. admin"
                    )
                    name = st.text_input(
                        "Nombre visible", key="setup_name", placeholder="Nombre y apellido"
                    )
                    password = st.text_input(
                        "Contraseña",
                        type="password",
                        key="setup_password",
                        placeholder="Mínimo 12 caracteres",
                    )
                    repeat = st.text_input(
                        "Repetir contraseña",
                        type="password",
                        key="setup_repeat",
                        placeholder="Repite la contraseña",
                    )
                    st.caption(
                        "12 caracteres como mínimo; mayúscula, minúscula, número y símbolo; sin tu usuario."
                    )
                    if st.form_submit_button("Crear administrador", type="primary"):
                        if password != repeat:
                            raise ValidationError("Las contraseñas no coinciden.")
                        st.session_state.challenge = c.auth.bootstrap(
                            username, name, password, setup_key=entered_key
                        )
                        st.session_state.auth_stage = "enroll"
                        st.rerun()
            elif "challenge" not in st.session_state:
                with st.form("login"):
                    username = st.text_input(
                        "Usuario", key="login_username", placeholder="Tu nombre de usuario"
                    )
                    password = st.text_input(
                        "Contraseña",
                        type="password",
                        key="login_password",
                        placeholder="Tu contraseña",
                    )
                    if st.form_submit_button("Iniciar sesión", type="primary"):
                        challenge, stage = c.auth.password_step(username, password)
                        st.session_state.challenge, st.session_state.auth_stage = challenge, stage
                        st.rerun()
                st.markdown(
                    '<p class="gs-hint">¿Perdiste tu autenticador? En el siguiente paso puedes usar un código de recuperación.</p>',
                    unsafe_allow_html=True,
                )
            if "challenge" in st.session_state:
                enroll = st.session_state.auth_stage == "enroll"
                if enroll:
                    qr, secret = c.auth.enrollment(st.session_state.challenge)
                    st.image(qr, width=210)
                    with st.expander("Configuración manual"):
                        st.code(secret)
                recovery = False if enroll else st.checkbox("Usar código de recuperación")
                with st.form("totp"):
                    code = st.text_input(
                        "Código de recuperación" if recovery else "Código de seis dígitos",
                        key="otp_code",
                        type="password" if recovery else "default",
                        placeholder="Código de recuperación" if recovery else "000000",
                    )
                    st.caption(
                        "La verificación expira en cinco minutos. Cada código TOTP se acepta una sola vez."
                    )
                    if st.form_submit_button("Verificar", type="primary"):
                        token, codes = c.auth.second_step(
                            st.session_state.challenge, code.strip(), enroll, recovery
                        )
                        st.session_state.token = token
                        st.session_state.recovery_once = codes
                        del st.session_state.challenge
                        st.rerun()
                if st.button("Volver"):
                    st.session_state.pop("challenge", None)
                    st.rerun()


# --------------------------------------------------------------------------------------------
# Inicio
# --------------------------------------------------------------------------------------------


def dashboard(c, token):
    c.auth.authorize(token)
    _head("Panorama de revisión")
    st.title("Panorama de revisión")
    st.caption("West Wall · mediciones históricas · política híbrida provisional")
    metrics = c.reader.metrics()
    rows, episodes = c.reader.rows, c.reviews.listing(token)
    n_prisms, n_rows, n_episodes = rows.prism_id.nunique(), len(rows), len(episodes)
    pending = int(episodes.human_status.eq("Pendiente").sum())
    interrupted = int(episodes.quality_interruption_flag.fillna(False).astype(bool).sum())
    bad_prisms = int(rows.loc[~rows.model_eligible, "prism_id"].nunique())

    main, side = st.columns([2.1, 1], gap="medium")
    with main:
        with st.container(key="gx_hero"):
            theme.html(
                '<div class="gx-eyebrow"><span class="gx-dot"></span>West Wall · Monitoreo activo</div>'
                '<h2 class="gx-hero-title">Monitoreo inteligente.<br>Decisiones geotécnicas precisas.</h2>'
                f'<p class="gx-hero-text">{n_episodes} episodios detectados sobre {n_prisms} prismas; '
                f"{pending} esperan revisión geotécnica.</p>"
            )
            st.info(
                "Las anomalías requieren revisión geotécnica y no constituyen predicciones de falla."
            )
            if st.button("Revisar candidatos pendientes", type="primary"):
                _go("Bandeja de revisión")
        reviewed_all = n_episodes > 0 and pending == 0
        _stepper(
            [
                (
                    "Ingesta de prismas",
                    f"{n_prisms} prismas · {n_rows:,} registros",
                    "done" if n_rows else "now",
                ),
                (
                    "Detección de anomalías",
                    f"{n_episodes} episodios",
                    "done" if n_episodes else "todo",
                ),
                ("Revisión geotécnica", f"{pending} pendientes", "done" if reviewed_all else "now"),
                ("Auditoría y reporte", "Tras la revisión", "now" if reviewed_all else "todo"),
            ]
        )
        _attention(
            [
                (
                    "◔",
                    "Episodios por revisar",
                    "Dictamen del especialista pendiente",
                    f"{pending} pendientes",
                    "warn" if pending else "ok",
                    "Ver episodios ↗",
                    "Bandeja de revisión",
                ),
                (
                    "◇",
                    "Prismas con registros no evaluables",
                    "La ausencia de datos no implica estabilidad",
                    f"{bad_prisms} prismas",
                    "warn" if bad_prisms else "ok",
                    "Validar prismas ↗",
                    "Prismas",
                ),
                (
                    "▤",
                    "Reporte general",
                    "PDF, CSV o JSON con trazabilidad",
                    "Disponible",
                    "info",
                    "Generar reporte ↗",
                    "Reportes",
                ),
            ]
        )
    with side:
        items = list(metrics.items())
        with st.container(key="gx_kpis"):
            for label, value in items[:3]:
                st.metric(label.capitalize(), f"{value:,}")
        with st.container(key="gx_status"):
            _section("Resumen de estado")
            for label, value in items[3:]:
                st.metric(label.capitalize(), f"{value:,}")
            theme.html(
                '<div class="gx-badges">'
                + theme.badge("Calculado", "ok")
                + theme.badge(
                    "En revisión" if pending else "Revisión al día", "warn" if pending else "ok"
                )
                + theme.badge(
                    "Sin interrupciones" if not interrupted else f"{interrupted} interrupciones",
                    "ok" if not interrupted else "warn",
                )
                + "</div>"
            )

    a, b = st.columns([1.4, 1])
    with a, st.container(key="gx_card_daily"):
        _section("Candidatos observados por fecha")
        daily = (
            rows.loc[rows.candidate_hybrid.fillna(False)]
            .groupby(rows.timestamp.dt.date)
            .size()
            .rename("Candidatos")
            .reset_index()
        )
        fig = px.bar(
            daily, x="timestamp", y="Candidatos", color_discrete_sequence=[theme.PALETTE["teal"]]
        )
        st.plotly_chart(theme.style_fig(fig, 300), width="stretch")
    with b, st.container(key="gx_card_status"):
        _section("Revisión humana")
        counts = (
            episodes.human_status.value_counts().rename_axis("Estado").reset_index(name="Episodios")
        )
        fig = px.bar(
            counts, x="Estado", y="Episodios", color_discrete_sequence=[theme.PALETTE["cyan"]]
        )
        st.plotly_chart(theme.style_fig(fig, 300), width="stretch")
    with st.container(key="gx_card_prism"):
        _section("Episodios por prisma")
        counts = (
            episodes.groupby("prism_id")
            .size()
            .sort_values(ascending=False)
            .rename("Episodios")
            .reset_index()
        )
        fig = px.bar(
            counts, x="prism_id", y="Episodios", color_discrete_sequence=[theme.PALETTE["teal_2"]]
        )
        st.plotly_chart(theme.style_fig(fig, 320), width="stretch")
    st.caption(
        f"Evaluables: {int(rows.model_eligible.sum()):,} · No evaluables: {int((~rows.model_eligible).sum()):,} · Última medición: {rows.timestamp.max()} · Integridad comprobada al cargar."
    )


# --------------------------------------------------------------------------------------------
# Revisión (bandeja + detalle)
# --------------------------------------------------------------------------------------------


def episode_detail(c, token, episode_id):
    c.auth.authorize(token)
    episode = c.reader.episodes.loc[c.reader.episodes.episode_id.eq(episode_id)].iloc[0]
    current = c.reviews.get(token, episode_id)
    st.subheader(f"Episodio · {episode.prism_id}")
    st.caption(episode_id)
    state = current.get("status", "Pendiente")
    theme.html(
        '<div class="gx-badges">'
        + theme.badge(state, "warn" if state == "Pendiente" else "ok")
        + (theme.badge("Con coincidencia", "info") if episode.agreement_count > 0 else "")
        + (theme.badge("Persistente", "info") if episode.union_mark_count >= 2 else "")
        + "</div>"
    )
    cols = st.columns(4)
    for col, label, value in zip(
        cols,
        ("Marcas", "Coincidencias", "Duración observada (h)", "No evaluables"),
        (
            episode.union_mark_count,
            episode.agreement_count,
            round(episode.duration_hours, 2),
            episode.ineligible_record_count,
        ),
    ):
        col.metric(label, value)
    st.write(episode.episode_explanation)
    with st.expander("Resumen retrospectivo y trazabilidad"):
        st.json(json.loads(episode.to_json(date_format="iso")))
    rows = c.reader.prism_series(episode.prism_id)
    with st.container(key="gx_card_series"):
        st.plotly_chart(series(rows, episode), width="stretch")
    st.caption(
        "Los máximos y la duración final son retrospectivos. Base q99=4.4398; IF q99=0.5873. Scores en escalas distintas."
    )
    with st.expander("Información causal por registro"):
        selected = c.reader.rows.loc[c.reader.rows.episode_id.eq(episode_id)]
        st.dataframe(
            selected[
                [
                    "timestamp",
                    "model_eligible",
                    "model_ineligibility_reason",
                    "baseline_score",
                    "isolation_forest_score",
                    "union_marks_last_72h",
                    "causal_state",
                    "model_available_at_observation",
                    "candidate_reason",
                ]
            ],
            hide_index=True,
        )
    st.subheader("Evaluación del especialista")
    with st.container(key="gx_dictamen"), st.form("review_form"):
        a, b = st.columns(2)
        status = a.selectbox(
            "Estado de revisión", STATUSES, index=STATUSES.index(current.get("status", "Pendiente"))
        )
        relevance = b.selectbox(
            "Relevancia profesional",
            RELEVANCE,
            index=RELEVANCE.index(current.get("relevance", "Indeterminado")),
        )
        comment = st.text_area("Comentario técnico", value=current.get("comment", ""))
        quality = st.text_area("Comentario de calidad", value=current.get("quality_comment", ""))
        follow = st.selectbox(
            "Seguimiento recomendado",
            FOLLOW_UP,
            index=FOLLOW_UP.index(current.get("follow_up", FOLLOW_UP[0])),
        )
        if st.form_submit_button("Guardar evaluación", type="primary"):
            c.reviews.save(
                token,
                episode_id,
                ReviewInput(
                    status=status,
                    relevance=relevance,
                    comment=comment,
                    quality_comment=quality,
                    follow_up=follow,
                    expected_version=current["version"],
                ),
            )
            st.success("Evaluación guardada con historial y auditoría.")
    with st.expander("Historial de evaluaciones"):
        history = c.reviews.history(token, episode_id)
        count = len(history)
        versions = "versión guardada" if count == 1 else "versiones guardadas"
        st.caption(f"Episodio {episode_id} · {count} {versions}")
        if history:
            st.dataframe(pd.DataFrame(history), hide_index=True)
        else:
            st.info("Este episodio todavía no tiene evaluaciones guardadas.")


def _restore_review_selection(key, options):
    """Restore module context from a non-widget key after Streamlit widget cleanup."""
    saved = st.session_state.get("review_saved_" + key)
    if key not in st.session_state and saved in options:
        st.session_state[key] = saved
    if key in st.session_state and st.session_state[key] not in options:
        st.session_state.pop(key)


def inbox(c, token):
    c.auth.authorize(token)
    _head("Bandeja de revisión")
    st.title("Bandeja de revisión")
    episodes = c.reviews.listing(token)
    _stats(
        [
            ("Episodios", len(episodes), "info"),
            ("Pendientes", int(episodes.human_status.eq("Pendiente").sum()), "warn"),
            ("Revisados", int(episodes.human_status.eq("Revisado").sum()), "ok"),
            (
                "Con interrupción",
                int(episodes.quality_interruption_flag.fillna(False).astype(bool).sum()),
                "mute",
            ),
        ]
    )
    with st.container(key="gx_filters"):
        a, b, d = st.columns(3)
        prism_options = ["Todos"] + sorted(episodes.prism_id.unique())
        _restore_review_selection("inbox_prism", prism_options)
        prism = a.selectbox("Prisma", prism_options, key="inbox_prism")
        st.session_state.review_saved_inbox_prism = prism
        status = b.selectbox("Estado", ["Todos"] + list(STATUSES))
        query = d.text_input("Buscar identificador")
        with st.expander("Filtros de evidencia y periodo"):
            dates = st.date_input(
                "Periodo",
                value=(
                    episodes.start_timestamp.min().date(),
                    episodes.last_observed_timestamp.max().date(),
                ),
            )
            agreement = st.checkbox("Con coincidencia")
            persistence = st.checkbox("Con persistencia")
            quality = st.checkbox("Con interrupción por calidad")
            policy = st.selectbox(
                "Política", ["Todas", "hybrid", "union", "consensus", "persistence"]
            )
            reviewer = st.selectbox(
                "Revisor", ["Todos"] + sorted(x for x in episodes.reviewer_id.unique() if x)
            )
    filtered = episodes.copy()
    if prism != "Todos":
        filtered = filtered.loc[filtered.prism_id.eq(prism)]
    if status != "Todos":
        filtered = filtered.loc[filtered.human_status.eq(status)]
    if query:
        filtered = filtered.loc[filtered.episode_id.str.contains(query, regex=False)]
    if agreement:
        filtered = filtered.loc[filtered.agreement_count.gt(0)]
    if persistence:
        filtered = filtered.loc[filtered.union_mark_count.ge(2)]
    if quality:
        filtered = filtered.loc[filtered.quality_interruption_flag]
    if policy != "Todas":
        filtered = filtered.loc[filtered.candidate_policies.str.contains(policy, regex=False)]
    if reviewer != "Todos":
        filtered = filtered.loc[filtered.reviewer_id.eq(reviewer)]
    if isinstance(dates, tuple) and len(dates) == 2:
        filtered = filtered.loc[
            filtered.start_timestamp.le(pd.Timestamp(dates[1]) + pd.Timedelta(days=1))
            & filtered.last_observed_timestamp.ge(pd.Timestamp(dates[0]))
        ]
    tabs = st.tabs(
        [
            "Candidatos híbridos",
            "Todos los episodios",
            "Marcas no seleccionadas",
            "Interrupciones de calidad",
            "Pendientes",
            "Revisados",
        ]
    )
    selections = [
        filtered.loc[filtered.candidate_policies.str.contains("hybrid")],
        filtered,
        c.reader.rows.loc[
            c.reader.rows.union_mark.fillna(False) & ~c.reader.rows.candidate_hybrid.fillna(False)
        ],
        filtered.loc[filtered.quality_interruption_flag],
        filtered.loc[filtered.human_status.eq("Pendiente")],
        filtered.loc[filtered.human_status.eq("Revisado")],
    ]
    for i, (tab, frame) in enumerate(zip(tabs, selections)):
        with tab:
            st.caption(f"{len(frame)} " + ("marcas conservadas" if i == 2 else "episodios"))
            cols = (
                ["episode_id", "prism_id", "timestamp", "candidate_reason"]
                if i == 2
                else [
                    "episode_id",
                    "prism_id",
                    "start_timestamp",
                    "last_observed_timestamp",
                    "union_mark_count",
                    "agreement_count",
                    "quality_interruption_flag",
                    "human_status",
                    "candidate_policies",
                ]
            )
            limit = c.settings.display_rows(token)
            total_pages = max(1, (len(frame) + limit - 1) // limit)
            key = f"inbox_page_{i}"
            if st.session_state.get(key, 1) > total_pages:
                st.session_state[key] = 1
            number = st.number_input(
                "Página de tabla", min_value=1, max_value=total_pages, value=1, key=key
            )
            st.dataframe(
                frame.iloc[(number - 1) * limit : number * limit][cols],
                hide_index=True,
                width="stretch",
            )
    episode_options = filtered.episode_id.tolist()
    _restore_review_selection("inbox_open_episode", episode_options)
    if filtered.empty:
        st.info("No hay episodios para los filtros seleccionados.")
    else:
        selected = st.selectbox(
            "Abrir episodio",
            episode_options,
            key="inbox_open_episode",
            format_func=lambda x: (
                f"{filtered.loc[filtered.episode_id.eq(x), 'prism_id'].iloc[0]} · {x}"
            ),
        )
        st.session_state.review_saved_inbox_open_episode = selected
        episode_detail(c, token, selected)


# --------------------------------------------------------------------------------------------
# Vista espacial
# --------------------------------------------------------------------------------------------


def spatial_view(c, token):
    from gsreview.presentation.spatial_workspace import render_workspace

    _head("Vista espacial")
    with st.container(key="gx_spatial"):
        render_workspace(c, token)


# --------------------------------------------------------------------------------------------
# Prismas
# --------------------------------------------------------------------------------------------


def prisms(c, token):
    c.auth.authorize(token)
    _head("Prismas")
    st.title("Detalle del prisma")
    chosen = st.selectbox("Prisma", sorted(c.reader.rows.prism_id.unique()), key="detail_prism")
    rows = c.reader.prism_series(chosen)
    a, b, d = st.columns(3)
    a.metric("Mediciones", len(rows))
    b.metric("Evaluables", int(rows.model_eligible.sum()))
    d.metric("No evaluables", int((~rows.model_eligible).sum()))
    if chosen == "30-1994":
        st.info(
            "Este prisma aparece únicamente en entrenamiento. Sus 15 registros evaluables fueron marcados por ambos métodos. Esto no demuestra una falla y requiere revisión de escala, calidad y contexto geotécnico."
        )
    st.caption(
        f"Periodo: {rows.timestamp.min()} a {rows.timestamp.max()} | Coordenadas de la última observación; unidad original."
    )
    st.dataframe(rows.tail(1)[["easting", "northing", "rl"]], hide_index=True)
    with st.container(key="gx_card_prism_series"):
        st.plotly_chart(series(rows), width="stretch")
    with st.container(key="gx_card_prism_rate"):
        fig = px.line(
            rows,
            x="timestamp",
            y="movement_rate_mm_per_day",
            title="Tasa derivada de movimiento (mm/día) · mediciones irregulares",
        )
        st.plotly_chart(theme.style_fig(fig), width="stretch")
    st.caption(
        "Aceleración: no disponible como característica congelada; no se inventa ni se incorpora al modelo."
    )
    st.dataframe(
        rows[
            [
                "timestamp",
                "elapsed_hours",
                "model_eligible",
                "model_ineligibility_reason",
                "causal_state",
                "candidate_reason",
            ]
        ],
        hide_index=True,
    )
    st.dataframe(c.reviews.listing(token).query("prism_id == @chosen"), hide_index=True)

    _section("Directorio de prismas", "Resumen de todos los prismas")
    search = st.text_input("Buscar prisma", key="prism_directory_search")
    everything = c.reader.rows
    features = getattr(c.reader, "features", None)
    if (
        "movement_rate_mm_per_day" not in everything.columns
        and "source_record_id" in everything.columns
        and features is not None
        and not features.empty
        and {"source_record_id", "movement_rate_mm_per_day"} <= set(features.columns)
    ):
        everything = everything.merge(
            features[["source_record_id", "movement_rate_mm_per_day"]].drop_duplicates(
                "source_record_id"
            ),
            on="source_record_id",
            how="left",
        )
    rate_col = (
        "movement_rate_mm_per_day" if "movement_rate_mm_per_day" in everything.columns else None
    )
    everything = everything.assign(_tasa=everything[rate_col] if rate_col else 0.0)
    directory = (
        everything.groupby("prism_id")
        .agg(
            Mediciones=("timestamp", "size"),
            Evaluables=("model_eligible", "sum"),
            Ultima=("timestamp", "max"),
            Tasa=("_tasa", lambda s: s.abs().max()),
        )
        .join(c.reviews.listing(token).groupby("prism_id").size().rename("Episodios"))
        .fillna({"Episodios": 0, "Tasa": 0})
        .reset_index()
        .rename(
            columns={
                "prism_id": "Prisma",
                "Ultima": "Última medición",
                "Tasa": "Tasa máx. (mm/día)",
            }
        )
    )
    if search:
        directory = directory.loc[directory["Prisma"].astype(str).str.contains(search, regex=False)]
    top = float(directory["Tasa máx. (mm/día)"].max()) if len(directory) else 1.0
    st.dataframe(
        directory,
        hide_index=True,
        width="stretch",
        column_config={
            "Tasa máx. (mm/día)": st.column_config.ProgressColumn(
                "Tasa máx. (mm/día)", format="%.2f", min_value=0.0, max_value=top or 1.0
            )
        },
    )


# --------------------------------------------------------------------------------------------
# Calidad de datos
# --------------------------------------------------------------------------------------------


def quality_view(c, token):
    c.auth.authorize(token)
    _head("Calidad de datos")
    st.title("Calidad y cobertura")
    rows = c.reader.rows
    bad = rows.loc[~rows.model_eligible]
    _stats(
        [
            ("Registros totales", f"{len(rows):,}", "info"),
            ("Evaluables", f"{int(rows.model_eligible.sum()):,}", "ok"),
            ("No evaluables", f"{len(bad):,}", "warn" if len(bad) else "ok"),
        ]
    )

    st.subheader("Importación de mediciones externas")
    st.caption(
        "Carga un archivo CSV para validar de forma segura su estructura y visualizar "
        "sus mediciones. Los datos históricos no serán modificados."
    )

    with st.expander("Ver formato CSV requerido"):
        st.code(
            "source_record_id,prism_id,timestamp,easting,northing,"
            "rl,movement_rate_mm_per_day,elapsed_hours\n"
            "R001,P001,2026-11-09T10:00:00Z,"
            "500000,8500000,1200,2.5,24",
            language="csv",
        )
        from gsreview.analytics.synthetic import sample_demo_csv_bytes

        st.download_button(
            "Descargar CSV de ejemplo (demo)",
            data=sample_demo_csv_bytes(),
            file_name="geoslope_demo_externo.csv",
            mime="text/csv",
            key="hu106_download_demo_csv",
        )

    uploaded_csv = st.file_uploader(
        "Seleccionar archivo de mediciones CSV",
        type=["csv"],
        key="hu106_csv_upload",
        max_upload_size=10,
    )

    if uploaded_csv is not None:
        content = uploaded_csv.getvalue()

        if len(content) > MAX_FILE_SIZE:
            st.error("El archivo supera el límite de 10 MB.")
        else:
            try:
                validated_data = validate_csv(
                    content,
                    filename=getattr(uploaded_csv, "name", None),
                    content_type=getattr(uploaded_csv, "type", None),
                )
            except ValidationError as exc:
                st.error(f"Archivo rechazado: {exc}")
            else:
                st.success("Archivo CSV validado correctamente.")
                st.metric("Registros importados para vista previa", len(validated_data))
                st.metric("Prismas identificados", validated_data["prism_id"].nunique())
                st.dataframe(validated_data.head(100), hide_index=True)
                from gsreview.application.scenarios import activate_external

                st.button(
                    "Usar como escenario externo",
                    key="activate_external_csv",
                    on_click=activate_external,
                    args=(
                        st.session_state,
                        validated_data,
                        {
                            "filename": getattr(uploaded_csv, "name", "CSV externo"),
                            "source_sha256": hashlib.sha256(content).hexdigest(),
                            "validation": "CSV structure only",
                        },
                    ),
                )
                st.info(
                    "Vista previa únicamente. Los registros no se han guardado "
                    "ni incorporado al análisis histórico."
                )

    st.divider()
    st.metric("Registros no evaluables", len(bad))
    st.info(
        "Ausencia de datos no significa estabilidad. La calidad se conserva separada de las marcas estadísticas."
    )
    counts = (
        bad.model_ineligibility_reason.value_counts()
        .rename_axis("Motivo")
        .reset_index(name="Registros")
    )
    st.dataframe(counts, hide_index=True)
    with st.container(key="gx_card_bad_prism"):
        _section("No evaluables por prisma")
        counts = bad.groupby("prism_id").size().rename("Registros").reset_index()
        fig = px.bar(
            counts, x="prism_id", y="Registros", color_discrete_sequence=[theme.PALETTE["gray"]]
        )
        st.plotly_chart(theme.style_fig(fig), width="stretch")
    with st.container(key="gx_card_bad_date"):
        _section("No evaluables por fecha")
        counts = bad.groupby(bad.timestamp.dt.date).size().rename("Registros").reset_index()
        fig = px.bar(
            counts, x="timestamp", y="Registros", color_discrete_sequence=[theme.PALETTE["gray"]]
        )
        st.plotly_chart(theme.style_fig(fig), width="stretch")
    st.dataframe(
        bad[
            [
                "prism_id",
                "timestamp",
                "model_ineligibility_reason",
                "hours_since_previous_observation",
            ]
        ],
        hide_index=True,
    )
    st.subheader("Episodios con interrupciones")
    e = c.reviews.listing(token)
    st.dataframe(e.loc[e.quality_interruption_flag], hide_index=True)
    st.subheader("Disponibilidad del modelo")
    st.write(
        "El modelo está disponible desde la frontera de validación: 15 de enero de 2014. Los estados de entrenamiento organizan resultados retrospectivos; no simulan operación en esas fechas."
    )
    st.dataframe(
        rows.groupby(["period", "model_available_at_observation"], dropna=False)
        .size()
        .rename("Registros")
        .reset_index(),
        hide_index=True,
    )
    _render_synthetic_panel(c, token)


def _render_synthetic_panel(c, token):
    st.subheader("Simulación sintética de monitoreo (HU-103)")
    st.caption(
        "Genera series temporales sintéticas de prismas para pruebas de monitoreo "
        "y validación funcional sin alterar los artefactos congelados."
    )
    with st.expander("Configurar y generar escenario sintético", expanded=False):
        with st.form("synthetic_generator_form"):
            col1, col2, col3 = st.columns(3)
            n_prisms = col1.number_input(
                "Número de prismas", min_value=4, max_value=40, value=12, step=1, key="syn_prisms"
            )
            days = col2.number_input(
                "Horizonte (días)", min_value=3, max_value=90, value=15, step=1, key="syn_days"
            )
            cadence = col3.selectbox("Cadencia (horas)", [6, 12, 24], index=1, key="syn_cadence")
            col4, col5, col6 = st.columns(3)
            deformed = col4.slider(
                "Fracción con deformación", 0.0, 1.0, 0.25, 0.05, key="syn_deformed"
            )
            noise = col5.number_input(
                "Ruido instrumental (mm)",
                min_value=0.05,
                max_value=5.0,
                value=0.35,
                step=0.05,
                key="syn_noise",
            )
            seed = col6.number_input(
                "Semilla reproducible",
                min_value=1,
                max_value=99999,
                value=42,
                step=1,
                key="syn_seed",
            )
            if st.form_submit_button("Generar datos sintéticos", type="primary"):
                st.session_state.synthetic_scenario = c.synthetic.generate(
                    token,
                    n_prisms=int(n_prisms),
                    days=int(days),
                    cadence_hours=int(cadence),
                    deformed_fraction=float(deformed),
                    noise_mm=float(noise),
                    seed=int(seed),
                )
        scenario = st.session_state.get("synthetic_scenario")
        if scenario:
            summary = scenario["summary"]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Prismas sintéticos", summary["prismas"])
            m2.metric("Registros generados", summary["registros"])
            m3.metric("Candidatos híbridos", summary["candidatos_hibridos"])
            m4.metric("Episodios simulados", summary["episodios"])
            syn_rows = scenario["records"]
            st.plotly_chart(
                px.line(
                    syn_rows.dropna(subset=["reported_3d_movement_mm"]),
                    x="timestamp",
                    y="reported_3d_movement_mm",
                    color="prism_id",
                    title="Desplazamiento 3D sintético acumulado (mm)",
                ),
                width="stretch",
            )
            from gsreview.analytics.synthetic import export_synthetic_records_to_csv
            from gsreview.application.scenarios import activate_external

            syn_csv = export_synthetic_records_to_csv(syn_rows)
            dl_col, ext_col = st.columns(2)
            dl_col.download_button(
                "Descargar mediciones sintéticas (CSV)",
                data=syn_csv,
                file_name=f"geoslope_sintetico_seed_{summary.get('semilla', 42)}.csv",
                mime="text/csv",
                key="syn_download_csv_btn",
                width="stretch",
            )
            validated_syn = validate_csv(syn_csv, filename="sintetico.csv")
            ext_col.button(
                "Analizar en escenario CSV externo",
                key="syn_open_as_external",
                on_click=activate_external,
                args=(
                    st.session_state,
                    validated_syn,
                    {
                        "filename": f"geoslope_sintetico_seed_{summary.get('semilla', 42)}.csv",
                        "source_sha256": hashlib.sha256(syn_csv).hexdigest(),
                        "validation": "CSV structure only",
                    },
                ),
                width="stretch",
            )
            st.dataframe(
                syn_rows[
                    [
                        "prism_id",
                        "timestamp",
                        "sector",
                        "easting",
                        "northing",
                        "rl",
                        "reported_3d_movement_mm",
                        "movement_rate_mm_per_day",
                        "causal_state",
                        "candidate_hybrid",
                    ]
                ].head(50),
                hide_index=True,
                width="stretch",
            )


# --------------------------------------------------------------------------------------------
# Reportes
# --------------------------------------------------------------------------------------------


def report_view(c, token):
    c.auth.authorize(token, "export")
    _head("Reportes")
    st.title("Reportes y trazabilidad")
    theme.html(
        '<div class="gx-formats">'
        '<div class="gx-format"><b>PDF</b><span>Informe legible para revisión y archivo</span></div>'
        '<div class="gx-format"><b>CSV</b><span>Tabla plana para análisis externo</span></div>'
        '<div class="gx-format"><b>JSON</b><span>Estructura completa con trazabilidad</span></div>'
        "</div>"
    )
    with st.container(key="gx_report"):
        scope = st.selectbox("Tipo de reporte", ["general", "episodio", "prisma"])
        object_id = ""
        if scope == "episodio":
            object_id = st.selectbox("Episodio", c.reader.episodes.episode_id.tolist())
        if scope == "prisma":
            object_id = st.selectbox("Prisma", sorted(c.reader.rows.prism_id.unique()))
        fmt = st.radio("Formato", ["PDF", "CSV", "JSON"], horizontal=True)
        signature = (scope, object_id, fmt)
        if st.button("Generar reporte", type="primary"):
            st.session_state.export_ready = (signature, c.reports.generate(token, *signature))
        prepared = st.session_state.get("export_ready")
        if prepared and prepared[0] == signature:
            mime = {"PDF": "application/pdf", "CSV": "text/csv", "JSON": "application/json"}[fmt]
            st.download_button(
                "Descargar reporte",
                prepared[1],
                file_name=f"GeoSlope_{scope}.{fmt.lower()}",
                mime=mime,
            )
    st.info(NOTICE)


# --------------------------------------------------------------------------------------------
# Usuarios
# --------------------------------------------------------------------------------------------


def users_view(c, token):
    c.auth.authorize(token, "users")
    _head("Usuarios")
    st.title("Usuarios y permisos")
    accounts = c.auth.safe_users(token)
    _stats(
        [
            ("Cuentas", len(accounts), "info"),
            ("Activas", sum(1 for u in accounts if u.get("active")), "ok"),
            (
                "Administradores",
                sum(1 for u in accounts if u.get("role") == "administrador"),
                "mute",
            ),
        ]
    )
    st.dataframe(pd.DataFrame(accounts), hide_index=True)
    with st.expander("Crear usuario"):
        with st.form("new_user"):
            username = st.text_input("Nuevo usuario")
            name = st.text_input("Nombre visible")
            role = st.selectbox("Rol", ["ingeniero", "administrador"])
            password = st.text_input("Contraseña temporal", type="password")
            st.caption(
                "Se exige TOTP y cambio de contraseña al primer acceso. Comunica la contraseña por un canal local autorizado."
            )
            if st.form_submit_button("Crear usuario"):
                c.auth.create_user(token, username, name, password, role)
                st.success("Usuario creado. Debe configurar TOTP al iniciar sesión.")
    target = st.selectbox("Cuenta", accounts, format_func=lambda u: u["username"])
    action = st.selectbox(
        "Acción", ["unlock", "force_change", "reset_totp", "revoke_sessions", "active", "role"]
    )
    value = None
    if action == "active":
        value = st.checkbox("Cuenta activa", value=target["active"])
    if action == "role":
        value = st.selectbox("Nuevo rol", ["ingeniero", "administrador"])
    confirm = st.checkbox("Confirmo la acción sobre la cuenta seleccionada")
    if st.button("Aplicar acción", disabled=not confirm):
        c.auth.user_action(token, target["id"], action, value)
        st.success(
            "Acción registrada. Las sesiones afectadas fueron invalidadas cuando corresponde."
        )
    st.subheader("Sesiones y verificaciones vigentes")
    st.dataframe(pd.DataFrame(c.auth.safe_sessions(token)), hide_index=True)
    st.subheader("Integridad y configuración de presentación")
    if st.button("Verificar artefactos congelados"):
        st.success(f"{c.reviews.verify_integrity(token)} artefactos íntegros.")
    with st.form("display_settings"):
        preference = st.selectbox("Filas por página de la bandeja", [20, 50, 100])
        if st.form_submit_button("Guardar preferencia"):
            c.settings.save(token, "display_rows", str(preference))
            st.success("Preferencia guardada. Los parámetros analíticos permanecen congelados.")


# --------------------------------------------------------------------------------------------
# Auditoría
# --------------------------------------------------------------------------------------------


def audit_view(c, token):
    _head("Auditoría")
    st.title("Auditoría")
    data = pd.DataFrame(c.reviews.audit(token))
    if data.empty:
        st.info("No hay eventos registrados.")
    else:
        action = st.selectbox("Evento", ["Todos"] + sorted(data.action.unique()))
        if action != "Todos":
            data = data.loc[data.action.eq(action)]
        data["fecha_utc"] = pd.to_datetime(data.timestamp, unit="s", utc=True)
        recent = data.sort_values("fecha_utc", ascending=False).head(6)
        items = "".join(
            f"<li>{theme.badge(r.action, _tone(r.action))}<b> {escape(str(r.actor))}</b>"
            f"<em>{r.fecha_utc:%Y-%m-%d %H:%M} UTC</em><p>{escape(str(r.detail))}</p></li>"
            for r in recent.itertuples()
        )
        theme.html(
            '<div class="gx-card"><div class="gx-section"><h3>Actividad reciente</h3>'
            f'<span>Últimos {len(recent)} eventos</span></div><ul class="gx-timeline">{items}</ul></div>'
        )
        st.dataframe(
            data[["fecha_utc", "actor", "action", "object_id", "detail"]],
            hide_index=True,
            width="stretch",
        )
    st.caption(
        "Registro de solo lectura. Protegido por triggers; un administrador del sistema operativo conserva control sobre los archivos locales."
    )


# --------------------------------------------------------------------------------------------
# Copias de seguridad y perfil
# --------------------------------------------------------------------------------------------


def backups_view(c, token):
    c.auth.authorize(token, "backup")
    _head("Copias de seguridad")
    st.title("Copias de seguridad cifradas")
    st.write(
        "Las copias requieren la misma clave local. Guarda una copia de la clave por separado, en un medio protegido."
    )
    if st.button("Crear copia de seguridad", type="primary"):
        c.backups.create(token)
        st.success("Copia cifrada creada y registrada.")
    copies = c.backups.list(token)
    if copies:
        selected = st.selectbox("Copia disponible", copies, format_func=lambda p: p.name)
        st.download_button(
            "Descargar copia cifrada", selected.read_bytes(), file_name=selected.name
        )
    uploaded = st.file_uploader("Copia a restaurar", type=["gsbackup"])
    confirmed = st.checkbox(
        "Confirmo reemplazar los datos de aplicación y cerrar todas las sesiones"
    )
    if st.button("Restaurar copia", disabled=not uploaded or not confirmed):
        c.backups.restore(token, uploaded.getvalue())
        st.session_state.clear()
        st.rerun()


def profile(c, token):
    actor = c.auth.authorize(token, "profile")
    _head("Mi perfil")
    st.title("Mi perfil")
    st.write(f"{actor['display_name']} · {actor['username']} · {actor['role']}")
    if actor["force_change"]:
        st.info("Cambia la contraseña temporal para continuar.")
    with st.form("change_password"):
        old = st.text_input("Contraseña actual", type="password")
        new = st.text_input("Nueva contraseña", type="password")
        repeat = st.text_input("Confirmar nueva contraseña", type="password")
        if st.form_submit_button("Cambiar contraseña"):
            if new != repeat:
                raise ValidationError("Las contraseñas no coinciden.")
            c.auth.change_password(token, old, new)
            st.session_state.clear()
            st.rerun()
    if not actor["force_change"]:
        with st.form("recover_codes"):
            password = st.text_input("Confirmar contraseña", type="password")
            otp = st.text_input("Código TOTP vigente")
            if st.form_submit_button("Regenerar códigos de recuperación"):
                st.session_state.recovery_once = c.auth.regenerate_recovery(token, password, otp)
                st.rerun()
        st.subheader("Mi historial de revisión")
        st.dataframe(pd.DataFrame(c.reviews.history(token)), hide_index=True)


# --------------------------------------------------------------------------------------------
# Asistente geotécnico híbrido (Gemini + Offline)
# --------------------------------------------------------------------------------------------


def assistant_view(c, token):
    c.auth.authorize(token, "read")
    has_key = c.assistant.has_api_key()
    active_scenario = st.session_state.get("active_scenario", "historical")
    from gsreview.application.scenarios import SCENARIOS
    from gsreview.application.workflow import scenario_frame

    active_frame = (
        scenario_frame(st.session_state, active_scenario)
        if active_scenario != "historical"
        else None
    )
    scenario_label = SCENARIOS.get(active_scenario, SCENARIOS["historical"]).label

    _head("Asistente IA", status="Gemini Flash conectado" if has_key else "Modo Offline")
    st.title("Asistente")
    st.caption(
        f"Escenario activo: **{scenario_label}** · Responde únicamente sobre monitoreo "
        "geotécnico y datos verificados de GeoSlope Review."
    )

    c1, c2 = st.columns([2.2, 1.0])
    with c1:
        prefer_ai = st.toggle(
            "Usar Gemini Flash (respaldo automático Offline)",
            value=has_key,
            disabled=not has_key,
            key="assistant_prefer_ai",
        )
    with c2:
        if st.button("Limpiar conversación", key="assistant_clear", width="stretch"):
            st.session_state.assistant_messages = []
            st.rerun()

    if "assistant_messages" not in st.session_state:
        st.session_state.assistant_messages = [
            {
                "role": "assistant",
                "content": (
                    "Hola. Soy el asistente de apoyo de **GeoSlope Review**. "
                    "Puedes preguntarme por el panorama general, prismas específicos (ej. `30-1994`), "
                    "episodios pendientes, indicadores `q99` o el formato CSV."
                ),
                "mode": "offline",
            }
        ]

    quick_prompts = (
        ("Resumen general", "Dame un resumen general del estado actual del monitoreo."),
        ("Top prismas críticos", "¿Cuáles son los 5 prismas con mayor tasa de movimiento?"),
        ("Episodios pendientes", "¿Cuántos episodios están pendientes de revisión humana?"),
        ("Formato CSV", "¿Qué columnas y reglas de seguridad exige el archivo CSV?"),
    )
    q_cols = st.columns(len(quick_prompts))
    queued_prompt = None
    for idx, (label, text) in enumerate(quick_prompts):
        if q_cols[idx].button(label, key=f"assistant_quick_{idx}", width="stretch"):
            queued_prompt = text

    with st.container(height=360):
        for msg in st.session_state.assistant_messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg["role"] == "assistant" and msg.get("mode"):
                    mode_label = {
                        "gemini": "Respondido con Gemini Flash · datos verificados",
                        "guardrail": "Control de alcance · solo monitoreo geotécnico",
                        "offline_fallback": "Respaldo Offline automático · datos verificados",
                        "offline": "Motor Offline · datos verificados",
                    }.get(msg["mode"], "Datos verificados")
                    st.caption(mode_label)

    with st.form("assistant_prompt_form", clear_on_submit=True):
        in_col, btn_col = st.columns([5.2, 1.0])
        typed_prompt = in_col.text_input(
            "Consulta",
            placeholder="Consulta sobre prismas, episodios, calidad de datos o CSV...",
            label_visibility="collapsed",
            key="assistant_prompt_input",
        )
        submitted = btn_col.form_submit_button("Enviar", type="primary", width="stretch")

    nav1, nav2, nav3 = st.columns(3)
    if nav1.button("Ir a Vista espacial", key="assistant_go_spatial", width="stretch"):
        _go("Vista espacial")
    if nav2.button("Ir a Bandeja de revisión", key="assistant_go_inbox", width="stretch"):
        _go("Bandeja de revisión")
    if nav3.button("Ir a Datos / CSV", key="assistant_go_data", width="stretch"):
        _go("Calidad de datos")

    prompt = queued_prompt or (typed_prompt.strip() if submitted else "")
    if prompt:
        history = list(st.session_state.assistant_messages)
        st.session_state.assistant_messages.append({"role": "user", "content": prompt})
        with st.spinner("Consultando datos verificados..."):
            result = c.assistant.ask(
                token,
                prompt,
                history=history,
                prefer_ai=bool(prefer_ai),
                scenario_id=active_scenario,
                scenario_frame=active_frame,
            )
        st.session_state.assistant_messages.append(
            {"role": "assistant", "content": result["answer"], "mode": result["mode"]}
        )
        st.rerun()

    st.info(NOTICE)


VIEWS = dict(
    zip(
        NAV,
        (
            dashboard,
            inbox,
            spatial_view,
            prisms,
            quality_view,
            report_view,
            assistant_view,
            users_view,
            audit_view,
            backups_view,
            profile,
        ),
    )
)
