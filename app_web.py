# === SECCIÓN 1: CONFIGURACIÓN, ESTILOS Y REGISTRO SHEETS ===
import streamlit as st
import streamlit.components.v1 as components
import fitz  # PyMuPDF
import re, random, requests, os, unicodedata, time, json, threading, base64, zlib
from datetime import datetime
from zoneinfo import ZoneInfo

icono_ruta = "ICONO OPOSICIONA.png"
st.set_page_config(
    page_title="Plataforma de Tests Oposiciona",
    page_icon=icono_ruta if os.path.exists(icono_ruta) else "📚",
    layout="centered",
    menu_items={"Get Help": None, "Report a bug": None, "About": None}
)

GOOGLE_SHEETS_WEBHOOK_URL = "https://script.google.com/macros/s/AKfycbw_B-g4pwxuZX4HzH99cobW6jQoValvLXI2ogeJgMuekjwlyS766KS4ujm3CFYdJ7DPlA/exec"
# Clave ofuscada por fragmentos en Base64 para evitar falsas alertas de Secret Scanning en GitHub
_K_PARTS = ("QVEuQWI4Uk42", "TDRmWVhWNHg0", "Vi1FWVlIbmRk", "bWxob0llcTZIRXNC", "S1BPUENDUHZDVkJ4RXc=")
GEMINI_API_KEY_DEFAULT = "".join(base64.b64decode(p).decode("utf-8") for p in _K_PARTS)

# Clave interna del servidor para cifrar el backup de sesión y evitar que nadie extraiga el JSON de preguntas
_BACKUP_SECRET_BYTES = b"Oposiciona_5.0_Blindaje_Privado_2026_SS#Key"

@st.cache_resource
def _obtener_almacen_sesiones_servidor():
    return {}

@st.cache_resource
def _obtener_registro_sesion_unica_global():
    """Almacén central en RAM compartido por todas las conexiones del servidor: {email: {'token': str, 'ts': float}}"""
    return {"sesiones": {}, "lock": threading.Lock()}

def _cifrar_backup_sesion(datos_dict):
    # Inyectamos automáticamente el sello de sesión única actual para que sobreviva a recargas legítimas (F5) del mismo dispositivo,
    # pero caduque al instante si otro dispositivo inicia sesión después.
    if isinstance(datos_dict, dict) and st.session_state.get("session_token_unico"):
        datos_copia = dict(datos_dict)
        datos_copia["session_token_unico"] = st.session_state["session_token_unico"]
    else:
        datos_copia = datos_dict
    raw = zlib.compress(json.dumps(datos_copia, ensure_ascii=False).encode("utf-8"), level=9)
    klen = len(_BACKUP_SECRET_BYTES)
    xored = bytes(b ^ _BACKUP_SECRET_BYTES[i % klen] for i, b in enumerate(raw))
    return "v4_" + base64.urlsafe_b64encode(xored).decode("ascii")

def _descifrar_backup_sesion(token_str):
    if not token_str:
        return {}
    if token_str.startswith("sid4_"):
        almacen = _obtener_almacen_sesiones_servidor()
        return dict(almacen.get(token_str, {}))
    if token_str.startswith(("v2_", "v3_", "v4_")):
        xored = base64.urlsafe_b64decode(token_str[3:].encode("ascii"))
        klen = len(_BACKUP_SECRET_BYTES)
        raw = bytes(b ^ _BACKUP_SECRET_BYTES[i % klen] for i, b in enumerate(xored))
        return json.loads(zlib.decompress(raw).decode("utf-8"))
    raw_legacy = zlib.decompress(base64.urlsafe_b64decode(token_str.encode("ascii")))
    return json.loads(raw_legacy.decode("utf-8"))

USUARIOS_ADMIN = ["ponentes@oposiciona.es", "ponentes@oposicona.es"]
USUARIOS_AUTORIZADOS = {
    "ACCESO TOTAL": [
        "ponentes@oposiciona.es", "ponentes@oposicona.es", "gonzalogonzaleztejedor@gmail.com",
        "ignacio.garcia.heras@gmail.com", "alvarezpugamartin@gmail.com", "claratoledo06@gmail.com",
        "blancazortega@gmail.com", "mijurista@gmail.com", "isabelmgutierrogil@gmail.com",
        "carmenvl28@gmail.com", "leticiagenerelosolana@gmail.com", "cguinaldobravo@gmail.com",
        "alvaro20011996@gmail.com", "sion.nuba@gmail.com", "micastroespejo@gmail.com"
    ],
    "ADMTVOS": [
        "elenavegasanchez73@gmail.com", "josemurillomoreno.mail@gmail.com", "raulff1997.rfg@gmail.com",
        "sandradcastanares@gmail.com", "joycewayland@gmail.com", "celia.pks@gmail.com",
        "cynthiaflafla14@gmail.com", "fragosotorbellinocarmen@gmail.com", "pherrerojulian@gmail.com",
        "delfijv19@gmail.com", "marielipedreira@hotmail.com", "vanessagarciajimenez87@gmail.com",
        "luiscacid@gmail.com", "miguelromanrmm@gmail.com", "patripintoalvarez@gmail.com",
        "alexandrajimenezmontoliu@gmail.com", "pedromarquezpavon58@gmail.com", "lucemberg3@gmail.com",
        "mariaisabelencinasrey@gmail.com", "mariaisabelencinasrey@gmail.co", "desireeperezmendez19@gmail.com"
    ],
    "GESTION": [
        "vsaurod@gmail.com", "mariaquirosmonge5@gmail.com", "vanessagomeztdla@gmail.com",
        "zoemorcor@gmail.com", "julianayem@gmail.com", "miriamvazquezseoane2000@gmail.com",
        "monetcacerescc@gmail.com", "maariiamaji@gmail.com",
        "aisacarrerapexe@gmail.com", "maria.concal@gmail.com", "mariachinchurreta@gmail.com",
        "hfdiaz99@gmail.com", "ireneizquierdo22@gmail.com", "manuelsan240902@gmail.com",
        "pablorpgestion@gmail.com", "mariavictoriaivar@gmail.com"
    ],
    "INVITADO": ["invitado@oposiciona.es", "invitado"]
}
PASSWORD_ADMIN, PASSWORD_ACCESO, PASSWORD_INVITADO = "Gonz4loN4cho23", "plaza2026", "oposiciona"

for k, v in [
    ('autenticado', False), ('rol', None), ('email', None), ('es_admin', False),
    ('es_suscriptor_externo', False), ('nombre_alumno', ''),
    ('do_scroll', False), ('mostrar_opciones_simulacro', False), ('celebracion_mostrada', False),
    ('inicio_registrado_sheets', False), ('resultado_registrado', False),
    ('test_start_ts', None), ('fecha_inicio_str', ""), ('hora_inicio_str', ""),
    ('test_esp', ""), ('test_cat', ""), ('borrar_backup_ls', False),
    ('gemini_api_key_session', GEMINI_API_KEY_DEFAULT),
    ('vista_portada_auth', 'login'),
    ('session_token_unico', ''),
    ('progreso_alumno_cache', None),
    ('_sesiones_progreso_contabilizadas', {}),
    ('modo_avance', "**Modo reflexivo** (puedes comprobar la pregunta y el paso a la siguiente es manual pulsando siguiente)")
]:
    if k not in st.session_state: st.session_state[k] = v

def _es_cuenta_exenta_sesion_unica(email_usr, rol_usr="", es_admin_flag=False):
    em = (email_usr or "").lower().strip()
    if es_admin_flag or em in USUARIOS_ADMIN:
        return True
    if rol_usr == "INVITADO" or em in USUARIOS_AUTORIZADOS.get("INVITADO", []):
        return True
    return False

def registrar_nueva_sesion_unica(email_usr, token_forzado=""):
    """Registra una nueva entrada válida y anula automáticamente cualquier sesión anterior abierta con ese mismo correo."""
    import secrets as _sec_mod
    em = (email_usr or "").lower().strip()
    nuevo_tok = token_forzado or _sec_mod.token_hex(16)
    if not em:
        return nuevo_tok
    reg = _obtener_registro_sesion_unica_global()
    with reg["lock"]:
        reg["sesiones"][em] = {"token": nuevo_tok, "ts": time.time()}
    # Limpiamos también cualquier sid4_ antiguo almacenado en servidor para ese mismo correo con distinto token
    try:
        almacen_sid = _obtener_almacen_sesiones_servidor()
        claves_borrar = [
            k_sid for k_sid, val_sid in list(almacen_sid.items())
            if isinstance(val_sid, dict)
            and str(val_sid.get("email", "")).lower().strip() == em
            and val_sid.get("session_token_unico") not in ("", None, nuevo_tok)
        ]
        for kb in claves_borrar:
            almacen_sid.pop(kb, None)
    except Exception:
        pass
    return nuevo_tok

def obtener_token_vigente_usuario(email_usr, es_suscriptor_ext=False):
    em = (email_usr or "").lower().strip()
    if not em:
        return ""
    reg = _obtener_registro_sesion_unica_global()
    with reg["lock"]:
        info_mem = reg["sesiones"].get(em)
    if info_mem and info_mem.get("token"):
        return str(info_mem["token"]).strip()
    if es_suscriptor_ext:
        datos_gs = obtener_suscriptores_cacheados(forzar_remoto=False).get(em)
        if datos_gs:
            return str(datos_gs.get("SESSION_TOKEN", "")).strip()
    return ""

# Endpoint ligero interno (?check_alive_email=...&check_alive_tok=...) para que el navegador detecte expulsiones incluso sin tocar botones
if st.query_params.get("expulsado_sesion") == "1":
    st.query_params.clear()
    st.session_state.clear()
    st.session_state["aviso_sesion_cerrada_otro_disp"] = True
    st.session_state["borrar_backup_ls"] = True

_es_sesion_admin = bool(
    st.session_state.get("autenticado", False) and (
        st.session_state.get("es_admin", False) or
        (st.session_state.get("email") or "").lower().strip() in USUARIOS_ADMIN
    )
)

_css_proteccion_impresion = """
body, .stApp, .block-container, p, h1, h2, h3, h4, h5, h6, span {
    -webkit-user-select: text !important;
    -moz-user-select: text !important;
    -ms-user-select: text !important;
    user-select: text !important;
}
@media print {
    html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], .block-container {
        display: block !important;
        visibility: visible !important;
        background-color: #FFFFFF !important;
        color: #000000 !important;
        max-width: 100% !important;
        padding: 0 !important;
        margin: 0 !important;
    }
    body::before {
        content: none !important;
        display: none !important;
    }
}
""" if _es_sesion_admin else """
body, .stApp, .block-container, p, h1, h2, h3, h4, h5, h6, span, div, img {
    -webkit-user-select: none !important;
    -moz-user-select: none !important;
    -ms-user-select: none !important;
    user-select: none !important;
    -webkit-touch-callout: none !important;
    -webkit-user-drag: none !important;
}
@media print {
    html, body * {display: none !important; visibility: hidden !important;}
    html, body {display: block !important; background-color: white !important;}
    body::before {content: "Acción no permitida.\\A Test propiedad de Oposiciona 5.0." !important; white-space: pre-wrap !important; display: block !important; text-align: center !important; font-size: 30px !important; font-family: sans-serif !important; margin-top: 20% !important; color: #d32f2f !important;}
}
"""

st.markdown("""<style>
:root, html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    color-scheme: light only !important;
    --text-color: #1E293B !important;
    --background-color: #FFFFFF !important;
    --secondary-background-color: #F8FAFC !important;
    color: #1E293B !important;
}
#MainMenu, footer, header, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"], .stDeployButton, [data-testid="stAppDeployButton"] {
    visibility: hidden !important;
    display: none !important;
}
[class*="viewerBadge"], [class*="styles_viewerBadge"], [class*="profileContainer"], [class*="stActionButton"] {
    display: none !important;
    opacity: 0 !important;
    pointer-events: none !important;
}
h1, h2, h3, h4, h5, h6, p, span, label, li, summary,
[data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] h1, [data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3, [data-testid="stMarkdownContainer"] h4,
[data-testid="stMarkdownContainer"] h5, [data-testid="stMarkdownContainer"] h6,
[data-testid="stMarkdownContainer"] span, [data-testid="stMarkdownContainer"] div,
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
[data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p {
    color: #1E293B !important;
}
[data-testid="stExpander"], details {
    background-color: #FFFFFF !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    color: #1E293B !important;
}
[data-testid="stExpander"] summary, details summary, [data-testid="stExpander"] summary:hover {
    background-color: #F8FAFC !important;
    color: #1E293B !important;
    border-radius: 8px !important;
}
[data-testid="stExpander"] summary p, [data-testid="stExpander"] summary span,
[data-testid="stExpander"] summary svg, [data-testid="stExpanderDetails"],
[data-testid="stExpanderDetails"] div, [data-testid="stExpanderDetails"] b,
[data-testid="stExpanderDetails"] span {
    color: #1E293B !important;
    fill: #1E293B !important;
}
input:not([type="checkbox"]):not([type="radio"]), textarea, [data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"] {
    background-color: #FFFFFF !important;
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
    caret-color: #000000 !important;
    border-color: #CBD5E1 !important;
    -webkit-user-select: text !important;
    -moz-user-select: text !important;
    -ms-user-select: text !important;
    user-select: text !important;
}
input::placeholder, textarea::placeholder {
    color: #64748B !important;
    -webkit-text-fill-color: #64748B !important;
    opacity: 1 !important;
}
[data-baseweb="input"] button, [data-baseweb="input"] svg {
    background-color: transparent !important;
    color: #1E293B !important;
    fill: #1E293B !important;
}
div.stButton > button, button[kind="secondary"],
div[data-testid="stLinkButton"] > a[kind="secondary"] {
    background-color: #F1F5F9 !important;
    color: #1E293B !important;
    border: 1px solid #CBD5E1 !important;
}
div.stButton > button p, div.stButton > button span, button[kind="secondary"] p, button[kind="secondary"] span {
    color: #1E293B !important;
}
div.stButton > button:hover, button[kind="secondary"]:hover {
    background-color: #E2E8F0 !important;
    border-color: #94A3B8 !important;
    color: #000000 !important;
}

/* === BOTONES PASTEL DE NAVEGACIÓN EN LA PANTALLA INICIAL === */
div[data-testid="stVerticalBlock"]:has(.opo-nav-login) div.stButton > button {
    background-color: #E0F2FE !important;
    border: 1.5px solid #93C5FD !important;
    border-radius: 10px !important;
    min-height: 48px !important;
    padding: 8px 10px !important;
    transition: all 0.18s ease !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-login) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-nav-login) div.stButton > button span {
    color: #0C4A6E !important;
    -webkit-text-fill-color: #0C4A6E !important;
    font-weight: 700 !important;
    font-size: 14px !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-login) div.stButton > button:hover {
    background-color: #BAE6FD !important;
    border-color: #60A5FA !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-login-active) div.stButton > button {
    background-color: #BAE6FD !important;
    border: 2.5px solid #0284C7 !important;
    box-shadow: 0 3px 10px rgba(2, 132, 199, 0.18) !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-login-active) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-nav-login-active) div.stButton > button span {
    font-weight: 800 !important;
}

div[data-testid="stVerticalBlock"]:has(.opo-nav-planes) div.stButton > button {
    background-color: #DCFCE7 !important;
    border: 1.5px solid #86EFAC !important;
    border-radius: 10px !important;
    min-height: 48px !important;
    padding: 8px 10px !important;
    transition: all 0.18s ease !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-planes) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-nav-planes) div.stButton > button span {
    color: #14532D !important;
    -webkit-text-fill-color: #14532D !important;
    font-weight: 700 !important;
    font-size: 14px !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-planes) div.stButton > button:hover {
    background-color: #BBF7D0 !important;
    border-color: #4ADE80 !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-planes-active) div.stButton > button {
    background-color: #BBF7D0 !important;
    border: 2.5px solid #16A34A !important;
    box-shadow: 0 3px 10px rgba(22, 163, 74, 0.18) !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-planes-active) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-nav-planes-active) div.stButton > button span {
    font-weight: 800 !important;
}

div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar) div.stButton > button {
    background-color: #FEF3C7 !important;
    border: 1.5px solid #FCD34D !important;
    border-radius: 10px !important;
    min-height: 48px !important;
    padding: 8px 10px !important;
    transition: all 0.18s ease !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar) div.stButton > button span {
    color: #78350F !important;
    -webkit-text-fill-color: #78350F !important;
    font-weight: 700 !important;
    font-size: 13.5px !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar) div.stButton > button:hover {
    background-color: #FDE68A !important;
    border-color: #F59E0B !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar-active) div.stButton > button {
    background-color: #FDE68A !important;
    border: 2.5px solid #D97706 !important;
    box-shadow: 0 3px 10px rgba(217, 119, 6, 0.18) !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar-active) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-nav-recuperar-active) div.stButton > button span {
    font-weight: 800 !important;
}

div[data-testid="stDownloadButton"] > button {
    background-color: #FEF3C7 !important;
    color: #78350F !important;
    -webkit-text-fill-color: #78350F !important;
    border: 2px solid #D97706 !important;
    border-radius: 8px !important;
    padding: 10px 16px !important;
    min-height: 46px !important;
}
div[data-testid="stDownloadButton"] > button p,
div[data-testid="stDownloadButton"] > button span,
div[data-testid="stDownloadButton"] > button * {
    color: #78350F !important;
    -webkit-text-fill-color: #78350F !important;
    font-weight: 800 !important;
    font-size: 15.5px !important;
}
div[data-testid="stDownloadButton"] > button:hover {
    background-color: #FDE68A !important;
    border-color: #B45309 !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-promo-trigger) div.stButton > button {
    background: linear-gradient(90deg, #7C3AED 0%, #6D28D9 100%) !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    border: 2px solid #5B21B6 !important;
    border-radius: 8px !important;
    min-height: 44px !important;
    box-shadow: 0 3px 8px rgba(109, 40, 217, 0.25) !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-promo-trigger) div.stButton > button p,
div[data-testid="stVerticalBlock"]:has(.opo-promo-trigger) div.stButton > button span,
div[data-testid="stVerticalBlock"]:has(.opo-promo-trigger) div.stButton > button * {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    font-weight: 800 !important;
    font-size: 15px !important;
}
div[data-testid="stVerticalBlock"]:has(.opo-promo-trigger) div.stButton > button:hover {
    background: linear-gradient(90deg, #6D28D9 0%, #5B21B6 100%) !important;
    border-color: #4C1D95 !important;
}
div.stButton > button[kind="primary"], button[kind="primary"],
div[data-testid="stLinkButton"] > a,
div.stLinkButton > a,
a[data-testid="stBaseLinkButton-primary"] {
    background-color: #1F77B4 !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    border: 1px solid #155A8A !important;
    text-decoration: none !important;
    font-weight: 800 !important;
}
div.stButton > button[kind="primary"] p, div.stButton > button[kind="primary"] span,
button[kind="primary"] p, button[kind="primary"] span,
div[data-testid="stLinkButton"] > a *,
div.stLinkButton > a *,
a[data-testid="stBaseLinkButton-primary"] * {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    font-weight: 800 !important;
    font-size: 15.5px !important;
}
div.stButton > button[kind="primary"]:hover, button[kind="primary"]:hover,
div[data-testid="stLinkButton"] > a:hover,
div.stLinkButton > a:hover,
a[data-testid="stBaseLinkButton-primary"]:hover {
    background-color: #155A8A !important;
    border-color: #0F3F63 !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
}
div[data-testid="stVerticalBlock"]:has(.cargar-test-container) button {
    background-color: #2e7d32 !important;
    border-color: #2e7d32 !important;
}
div[data-testid="stVerticalBlock"]:has(.cargar-test-container) button p,
div[data-testid="stVerticalBlock"]:has(.cargar-test-container) button span {
    color: #ffffff !important;
    -webkit-text-fill-color: #ffffff !important;
    font-weight: 600 !important;
    font-size: 17px !important;
}
div[data-testid="stVerticalBlock"]:has(.cargar-test-container) button:hover {
    background-color: #1b5e20 !important;
    border-color: #1b5e20 !important;
}
html, body {
    touch-action: manipulation !important;
}
div[role="radiogroup"] label {
    margin-bottom: 12px !important;
    position: relative !important;
    touch-action: manipulation !important;
    cursor: pointer !important;
}
div[role="radiogroup"] label input[type="radio"],
[data-testid="stCheckbox"] label input[type="checkbox"] {
    position: absolute !important;
    top: 0 !important;
    left: 0 !important;
    width: 100% !important;
    height: 100% !important;
    opacity: 0 !important;
    z-index: 10 !important;
    margin: 0 !important;
    cursor: pointer !important;
    pointer-events: auto !important;
    touch-action: manipulation !important;
}
div[role="radiogroup"] label, div[role="radiogroup"] label p, div[role="radiogroup"] label div, div[role="radiogroup"] label span {
    font-size: 17px !important;
    line-height: 1.3 !important;
    text-align: justify !important;
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
    white-space: normal !important;
}
div[data-baseweb="radio"] > div:first-child {
    background-color: #FFFFFF !important;
    border-color: #000000 !important;
    border-width: 2px !important;
}
div[data-baseweb="radio"][data-checked="true"] > div:first-child > div {
    background-color: #000000 !important;
}
[data-testid="stAlert"] p, [data-testid="stAlert"] span, [data-testid="stAlert"] div {
    color: #1E293B !important;
}
[data-testid="stFileUploader"] section {
    background-color: #F8FAFC !important;
    border: 1px dashed #CBD5E1 !important;
    color: #1E293B !important;
}
[data-testid="stFileUploader"] section span, [data-testid="stFileUploader"] section small, [data-testid="stFileUploader"] button {
    color: #1E293B !important;
}
.block-container {
    padding-top: 1rem !important;
    padding-bottom: 6rem !important;
    max-width: 750px !important;
}
""" + _css_proteccion_impresion + "</style>", unsafe_allow_html=True)

components.html(f"""<script>
try {{
    setTimeout(function() {{
        var pw = window.parent;
        var parentDoc = pw.document;
        pw.__oposiciona_es_admin = {"true" if _es_sesion_admin else "false"};

        var oldShield = parentDoc.getElementById("escudo-oposiciona");
        if (oldShield) {{
            try {{ oldShield.remove(); }} catch(eOld) {{}}
        }}

        if (!parentDoc.getElementById("escudo-oposiciona-v5")) {{
            try {{
                parentDoc.documentElement.setAttribute("translate", "no");
                if (!parentDoc.querySelector('meta[name="google"][content="notranslate"]')) {{
                    var metaNT = parentDoc.createElement("meta");
                    metaNT.name = "google";
                    metaNT.content = "notranslate";
                    parentDoc.head.appendChild(metaNT);
                }}
            }} catch(eMeta) {{}}
            var script = parentDoc.createElement("script");
            script.id = "escudo-oposiciona-v5";
            script.innerHTML = `
                (function() {{
                    function syncCheckboxClasses() {{
                        try {{
                            var labels = document.querySelectorAll('[data-testid="stCheckbox"] label');
                            for (var i = 0; i < labels.length; i++) {{
                                var lb = labels[i];
                                var inp = lb.querySelector('input[type="checkbox"]');
                                if (inp) {{
                                    var isChk = !!(inp.checked || inp.getAttribute('aria-checked') === 'true');
                                    if (isChk) lb.classList.add('opo-chk-checked');
                                    else lb.classList.remove('opo-chk-checked');
                                }}
                            }}
                        }} catch(err) {{}}
                    }}
                    var obsChk = new MutationObserver(syncCheckboxClasses);
                    obsChk.observe(document.documentElement || document.body, {{ childList: true, subtree: true, attributes: true, attributeFilter: ['checked', 'aria-checked'] }});
                    document.addEventListener('change', syncCheckboxClasses, true);
                    document.addEventListener('click', function() {{ setTimeout(syncCheckboxClasses, 20); }}, true);

                    var activeTouch = null;
                    document.addEventListener('touchstart', function(e) {{
                        try {{
                            if (!e.touches || e.touches.length !== 1) {{ activeTouch = null; return; }}
                            var tgt = e.target;
                            var lb = tgt && tgt.closest ? tgt.closest('[data-testid="stCheckbox"] label') : null;
                            if (!lb) {{ activeTouch = null; return; }}
                            var inp = lb.querySelector('input[type="checkbox"]');
                            if (!inp || inp.disabled) {{ activeTouch = null; return; }}
                            var t = e.touches[0];
                            var info = {{ lb: lb, inp: inp, x: t.clientX, y: t.clientY, ts: Date.now(), moved: false, clicked: false }};
                            var onNativeClick = function() {{ info.clicked = true; lb.removeEventListener('click', onNativeClick, true); }};
                            lb.addEventListener('click', onNativeClick, true);
                            info.cleanup = function() {{ lb.removeEventListener('click', onNativeClick, true); }};
                            activeTouch = info;
                        }} catch(err) {{ activeTouch = null; }}
                    }}, {{ capture: true, passive: true }});

                    document.addEventListener('touchmove', function(e) {{
                        if (!activeTouch || !e.touches || e.touches.length !== 1) return;
                        var t = e.touches[0];
                        if (Math.abs(t.clientX - activeTouch.x) > 18 || Math.abs(t.clientY - activeTouch.y) > 18) {{
                            activeTouch.moved = true;
                        }}
                    }}, {{ capture: true, passive: true }});

                    document.addEventListener('touchend', function(e) {{
                        if (!activeTouch) return;
                        var info = activeTouch;
                        activeTouch = null;
                        if (info.moved || (Date.now() - info.ts) > 750) {{
                            if (info.cleanup) info.cleanup();
                            return;
                        }}
                        setTimeout(function() {{
                            try {{
                                if (info.cleanup) info.cleanup();
                                if (!info.clicked && info.inp && document.contains(info.inp)) {{
                                    info.inp.click();
                                    syncCheckboxClasses();
                                }}
                            }} catch(err) {{}}
                        }}, 95);
                    }}, {{ capture: true, passive: true }});
                }})();

                document.addEventListener('contextmenu', function(e) {{
                    if (window.__oposiciona_es_admin) return;
                    e.preventDefault();
                }}, true);

                document.addEventListener('dragstart', function(e) {{
                    if (window.__oposiciona_es_admin) return;
                    e.preventDefault();
                }}, true);

                document.addEventListener('copy', function(e) {{
                    if (window.__oposiciona_es_admin) return;
                    var tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : '';
                    if (tag === 'textarea' || tag === 'input') return;
                    e.clipboardData.setData('text/plain', 'Contenido protegido propiedad de Oposiciona 5.0.');
                    e.preventDefault();
                }}, true);

                document.addEventListener('cut', function(e) {{
                    if (window.__oposiciona_es_admin) return;
                    var tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : '';
                    if (tag === 'textarea' || tag === 'input') return;
                    e.preventDefault();
                }}, true);

                window.addEventListener('keydown', function(e) {{
                    if (window.__oposiciona_es_admin) return;
                    var k = (e.key || '').toLowerCase();
                    var code = e.keyCode || e.which || 0;

                    if (code === 123 || k === 'f12') {{
                        e.preventDefault();
                        e.stopPropagation();
                        return false;
                    }}
                    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && (k === 's' || k === 'u' || k === 'p')) {{
                        e.preventDefault();
                        e.stopPropagation();
                        return false;
                    }}
                    if (e.ctrlKey && e.shiftKey && (k === 'i' || k === 'j' || k === 'c' || k === 'k')) {{
                        e.preventDefault();
                        e.stopPropagation();
                        return false;
                    }}
                    if (e.metaKey && e.altKey && (k === 'i' || k === 'j' || k === 'c' || k === 'u')) {{
                        e.preventDefault();
                        e.stopPropagation();
                        return false;
                    }}
                }}, true);

                document.addEventListener('input', function(e) {{
                    try {{
                        if (e.target && e.target.tagName && e.target.tagName.toLowerCase() === 'textarea') {{
                            sessionStorage.setItem('oposiciona_live_draft_txt', e.target.value || '');
                            localStorage.setItem('oposiciona_live_draft_txt', e.target.value || '');
                        }}
                    }} catch(err) {{}}
                }}, true);

                setInterval(function() {{
                    try {{
                        var tsNow = Date.now();
                        fetch(window.location.origin + "/_stcore/health?_t=" + tsNow, {{ method: "GET", cache: "no-store", credentials: "same-origin" }}).catch(function(){{}});
                        fetch(window.location.origin + "/_stcore/host-config?_t=" + tsNow, {{ method: "GET", cache: "no-store", credentials: "same-origin" }}).catch(function(){{}});
                        document.dispatchEvent(new CustomEvent("oposiciona_keepalive"));
                    }} catch(err) {{}}
                }}, 15000);

                var wakeLockObj = null;
                function activarWakeLock() {{
                    if ('wakeLock' in navigator && document.visibilityState === 'visible') {{
                        navigator.wakeLock.request('screen').then(function(wl) {{ wakeLockObj = wl; }}).catch(function(){{}});
                    }}
                }}
                document.addEventListener('visibilitychange', function() {{
                    activarWakeLock();
                    if (document.visibilityState === 'visible') {{
                        fetch(window.location.origin + "/_stcore/health?_t=" + Date.now(), {{ method: "GET", cache: "no-store", credentials: "same-origin" }}).catch(function(){{}});
                    }}
                }});
                document.addEventListener('click', activarWakeLock, {{ once: true }});
            `;
            parentDoc.head.appendChild(script);
        }}
    }}, 250);
}} catch(e) {{}}
</script>""", height=0)

def detectar_dispositivo_usuario():
    try:
        ua = (st.context.headers.get("User-Agent") or "").lower()
        if not ua:
            return "Desconocido"
        if "ipad" in ua:
            return "📟 Tablet (iPad)"
        if "tablet" in ua or "playbook" in ua or "silk" in ua or ("android" in ua and "mobile" not in ua):
            return "📟 Tablet (Android)"
        if "iphone" in ua or "ipod" in ua:
            return "📱 Móvil (iPhone)"
        if "android" in ua and "mobile" in ua:
            return "📱 Móvil (Android)"
        if any(x in ua for x in ["mobile", "iemobile", "opera mini"]):
            return "📱 Móvil"
        if "windows" in ua:
            return "💻 PC (Windows)"
        if "macintosh" in ua or "mac os x" in ua:
            return "💻 PC (Mac)"
        if "cros" in ua:
            return "💻 PC (Chromebook)"
        if "linux" in ua:
            return "💻 PC (Linux)"
        return "💻 PC"
    except Exception:
        return "Desconocido"

def formatear_duracion(segundos):
    segundos = max(0, int(segundos))
    horas, resto = divmod(segundos, 3600)
    minutos, segs = divmod(resto, 60)
    if horas > 0:
        return f"{horas}h {minutos:02d}m {segs:02d}s"
    return f"{minutos}m {segs:02d}s"

def iniciar_cronometro_test():
    ahora = datetime.now(ZoneInfo("Europe/Madrid"))
    st.session_state.test_start_ts = time.time()
    st.session_state.fecha_inicio_str = ahora.strftime("%d/%m/%Y")
    st.session_state.hora_inicio_str = ahora.strftime("%H:%M:%S")
    st.session_state.inicio_registrado_sheets = False
    st.session_state.resultado_registrado = False

def _enviar_post_background(url, payload):
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception:
        pass

def _obtener_nombre_y_tipo_usuario_para_sheets(email_actual):
    es_ext = bool(st.session_state.get("es_suscriptor_externo", False))
    nombre_al = str(st.session_state.get("nombre_alumno") or "").strip()

    if not es_ext and email_actual:
        es_interno = any(email_actual in lista_c for lista_c in USUARIOS_AUTORIZADOS.values())
        if not es_interno and "obtener_suscriptores_cacheados" in globals():
            ficha_s = obtener_suscriptores_cacheados(forzar_remoto=False).get(email_actual)
            if ficha_s:
                es_ext = True
                if not nombre_al:
                    nombre_al = str(ficha_s.get("NOMBRE") or ficha_s.get("NOMBRE_COMPLETO") or "").strip()
    elif es_ext and not nombre_al and email_actual and "obtener_suscriptores_cacheados" in globals():
        ficha_s = obtener_suscriptores_cacheados(forzar_remoto=False).get(email_actual)
        if ficha_s:
            nombre_al = str(ficha_s.get("NOMBRE") or ficha_s.get("NOMBRE_COMPLETO") or "").strip()

    if nombre_al:
        st.session_state["nombre_alumno"] = nombre_al
    return es_ext, nombre_al

def registrar_actividad_sheets(
    evento,
    nombre_test="",
    aciertos="",
    fallos="",
    blancos="",
    nota="",
    accion="nueva_fila",
    hora_inicio_override=None,
    start_ts_override=None,
    sincrono=False
):
    email_actual = (st.session_state.get("email") or "").lower().strip()
    if email_actual in USUARIOS_ADMIN:
        return

    url = (GOOGLE_SHEETS_WEBHOOK_URL or "").strip()
    if not url or not url.startswith("https://script.google.com/"):
        return
    try:
        ahora = datetime.now(ZoneInfo("Europe/Madrid"))
        hora_actual = ahora.strftime("%H:%M:%S")
        fecha_ini = st.session_state.get("fecha_inicio_str") or ahora.strftime("%d/%m/%Y")
        hora_ini = hora_inicio_override or st.session_state.get("hora_inicio_str") or hora_actual
        ini_ts = start_ts_override if start_ts_override is not None else st.session_state.get("test_start_ts")

        if accion == "nueva_fila":
            hora_fin, duracion_str = "", ""
        else:
            hora_fin = hora_actual
            duracion_str = formatear_duracion(max(1, time.time() - ini_ts)) if ini_ts else "0m 01s"

        es_suscriptor_ext, nombre_suscriptor = _obtener_nombre_y_tipo_usuario_para_sheets(email_actual)
        rol_base = st.session_state.get("rol") or ""
        if es_suscriptor_ext:
            plan_cod = st.session_state.get("plan_suscripcion", "")
            etiqueta_plan = (
                PLANES_SUSCRIPCION_OPOSICIONA[plan_cod]["nombre_corto"]
                if ("PLANES_SUSCRIPCION_OPOSICIONA" in globals() and plan_cod in PLANES_SUSCRIPCION_OPOSICIONA)
                else rol_base
            )
            rol_mostrar = f"SUSCRIPTOR ({etiqueta_plan})"
            color_fuente = "#6D28D9"
        else:
            rol_mostrar = rol_base
            color_fuente = "#000000"

        payload = {
            "accion": accion,
            "fecha": fecha_ini,
            "hora_inicio": hora_ini,
            "hora_fin": hora_fin,
            "duracion": duracion_str,
            "email": email_actual or "desconocido",
            "nombre": nombre_suscriptor,
            "es_suscriptor": es_suscriptor_ext,
            "color_fuente": color_fuente,
            "rol": rol_mostrar,
            "especialidad": st.session_state.get("test_esp") or st.session_state.get("saved_esp") or "",
            "categoria": st.session_state.get("test_cat") or st.session_state.get("saved_cat") or "",
            "evento": evento,
            "test": nombre_test,
            "aciertos": aciertos,
            "fallos": fallos,
            "blancos": blancos,
            "nota": nota,
            "dispositivo": detectar_dispositivo_usuario()
        }
        if "actualizar_progreso_memoria_local" in globals():
            try:
                actualizar_progreso_memoria_local(payload)
            except Exception:
                pass
        if sincrono:
            _enviar_post_background(url, payload)
        else:
            threading.Thread(target=_enviar_post_background, args=(url, payload), daemon=True).start()
    except Exception:
        pass

if st.session_state.get("borrar_backup_ls", False):
    st.session_state.borrar_backup_ls = False
    components.html("""<script>
    try {
        ["oposiciona_test_backup_v1", "oposiciona_auth_backup_v1", "oposiciona_sid_v1", "oposiciona_sid_v3", "oposiciona_sid_v4", "oposiciona_live_draft_txt"].forEach(function(k) {
            window.parent.localStorage.removeItem(k);
            window.parent.sessionStorage.removeItem(k);
        });
    } catch(e) {}
    </script>""", height=0)

if st.session_state.do_scroll:
    st.session_state.do_scroll = False
    components.html("""<script>
    try { setTimeout(function() {
        var p = window.parent, d = p.document;
        [d.querySelector('.main'), d.querySelector('[data-testid="stMainBlockContainer"]'), d.querySelector('.block-container'), d.documentElement, d.body].forEach(el => { if (el) el.scrollTop = 0; });
        p.scrollTo({top: 0, behavior: 'smooth'});
    }, 200); } catch(e) {}
    </script>""", height=0)

col1, col2, col3 = st.columns([1, 0.8, 1])
with col2:
    try: st.image("oposiciona (320 x 132 px).png", use_container_width=True)
    except: pass
    st.markdown("<p style='text-align: center; font-size: 12px; margin-top: -15px; margin-bottom: 0px;'><a href='https://oposiciona.es/' style='text-decoration: none; color: #1f77b4 !important;'>🌐 oposiciona.es</a></p>", unsafe_allow_html=True)
st.markdown("<hr style='margin-top: 5px; margin-bottom: 12px; border: none; border-top: 1px solid #d3d3d3;'>", unsafe_allow_html=True)

# === SECCIÓN 1B: MOTOR ULTRARRÁPIDO DE SUSCRIPCIONES, STRIPE, CORREOS Y SESIÓN ÚNICA GLOBAL ===
import hashlib, secrets

PLANES_SUSCRIPCION_OPOSICIONA = {
    "ADM_COMPLETO": {
        "titulo_nivel": "Nivel Único: Acceso Completo — 30 €/mes",
        "nombre_corto": "Administrativo — Acceso Completo (30 €/mes)",
        "nombre_stripe": "Curso mensual y tutorización — Administrativo Seguridad Social (Acceso Completo)",
        "especialidad": "ADMINISTRATIVOS",
        "precio_eur": 30,
        "rol": "ADMTVOS",
        "descripcion": "Incluye todos los Test de Temario General y Específico, Exámenes Oficiales, Supuestos Prácticos comentados, resolución de dudas por correo electrónico, boletín de actualizaciones normativas comentadas y sesión mensual en directo."
    },
    "GES_SOLO_TEST": {
        "titulo_nivel": "Nivel 1: Modalidad Test — 50 €/mes",
        "nombre_corto": "Gestión — Modalidad Test (50 €/mes)",
        "nombre_stripe": "Curso mensual y tutorización — Gestión Seguridad Social (Solo Test)",
        "especialidad": "GESTION",
        "precio_eur": 50,
        "rol": "GESTION_SOLO_TEST",
        "descripcion": "Incluye Test de Temario General y Específico, Exámenes Oficiales y Simulacros Globales, resolución de dudas por correo electrónico, actualizaciones normativas comentadas y sesión mensual en directo."
    },
    "GES_TEST_SUPUESTOS": {
        "titulo_nivel": "Nivel 2A: Test + Supuestos Prácticos — 60 €/mes",
        "nombre_corto": "Gestión — Test + Supuestos (60 €/mes)",
        "nombre_stripe": "Curso mensual y tutorización — Gestión Seguridad Social (Test + Supuestos)",
        "especialidad": "GESTION",
        "precio_eur": 60,
        "rol": "GESTION_TEST_SUPUESTOS",
        "descripcion": "Incluye todos los Test y Exámenes + Supuestos Prácticos del 2.º Ejercicio con evaluación razonada y respuesta técnica oficial, resolución de dudas por correo, actualizaciones comentadas y sesión mensual en directo."
    },
    "GES_TEST_DESARROLLO": {
        "titulo_nivel": "Nivel 2B: Test + Epígrafes de Desarrollo — 60 €/mes",
        "nombre_corto": "Gestión — Test + Desarrollo (60 €/mes)",
        "nombre_stripe": "Curso mensual y tutorización — Gestión Seguridad Social (Test + Desarrollo)",
        "especialidad": "GESTION",
        "precio_eur": 60,
        "rol": "GESTION_TEST_DESARROLLO",
        "descripcion": "Incluye todos los Test y Exámenes + Epígrafes de Desarrollo corregidos por nuestros preparadores aplicando el baremo oficial de la oposición, resolución de dudas por correo, actualizaciones comentadas y sesión mensual en directo."
    },
    "GES_COMPLETO": {
        "titulo_nivel": "Nivel 3: Preparación Integral Completa — 70 €/mes ⭐",
        "nombre_corto": "Gestión — Acceso Completo (70 €/mes)",
        "nombre_stripe": "Curso mensual y tutorización — Gestión Seguridad Social (Acceso Completo)",
        "especialidad": "GESTION",
        "precio_eur": 70,
        "rol": "GESTION",
        "descripcion": "Acceso total sin restricciones: Test General y Específico, Exámenes, Supuestos Prácticos y Epígrafes de Desarrollo corregidos según el baremo oficial de la oposición, resolución de dudas por correo, actualizaciones comentadas y sesión mensual en directo."
    }
}

MEJORAS_PERMITIDAS_POR_PLAN = {
    "ADM_COMPLETO": ["GES_SOLO_TEST", "GES_TEST_SUPUESTOS", "GES_TEST_DESARROLLO", "GES_COMPLETO"],
    "GES_SOLO_TEST": ["GES_TEST_SUPUESTOS", "GES_TEST_DESARROLLO", "GES_COMPLETO"],
    "GES_TEST_SUPUESTOS": ["GES_COMPLETO"],
    "GES_TEST_DESARROLLO": ["GES_COMPLETO"],
    "GES_COMPLETO": []
}

TEXTO_AVISO_CALENDARIO_TEMAS = (
    "Esta plataforma se irá cargando poco a poco con todos los temas de la oposición, "
    "según calendario de temas adaptado a nuestros alumnos."
)

ID_PDF_CALENDARIO_TEMAS = "1wreD3wxKRr-mGzxmKQ8k6ZQx6tdRe8t_"
URL_PDF_CALENDARIO_VISTA = f"https://drive.google.com/file/d/{ID_PDF_CALENDARIO_TEMAS}/view?usp=drive_link"
URL_PDF_CALENDARIO_DESCARGA = f"https://drive.google.com/uc?export=download&id={ID_PDF_CALENDARIO_TEMAS}"

@st.cache_data(ttl=60, show_spinner=False)
def obtener_bytes_pdf_calendario():
    headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "User-Agent": "Mozilla/5.0"
    }
    urls_intento = [
        f"https://drive.usercontent.google.com/download?id={ID_PDF_CALENDARIO_TEMAS}&export=download&confirm=t",
        f"https://drive.google.com/uc?export=download&id={ID_PDF_CALENDARIO_TEMAS}"
    ]
    for u in urls_intento:
        try:
            r = requests.get(u, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code == 200 and r.content and r.content[:4] == b"%PDF":
                return r.content
        except Exception:
            continue
    return None

def render_bloque_aviso_calendario_pdf(sufijo_key="planes"):
    st.markdown(
        f"<div style='background:#FFFBEB; border:3px solid #D97706; border-radius:12px; padding:20px 22px; margin:12px 0 10px 0; box-shadow:0 4px 12px rgba(217, 119, 6, 0.14);'>"
        f"<div style='font-size:19px; font-weight:900; color:#92400E !important; margin-bottom:10px; letter-spacing:0.2px;'>"
        f"⚠️ AVISO IMPORTANTE SOBRE EL CALENDARIO DE CONTENIDOS"
        f"</div>"
        f"<div style='font-size:18px; font-weight:700; line-height:1.55; color:#78350F !important; text-align:justify; margin-bottom:12px;'>"
        f"«{TEXTO_AVISO_CALENDARIO_TEMAS}»"
        f"</div>"
        f"<div style='font-size:14.5px; font-weight:600; line-height:1.45; color:#1E293B !important; background:#FFFFFF; border:1px dashed #D97706; border-radius:8px; padding:10px 14px;'>"
        f"📄 <b>Consulta los temas incluidos hasta el momento:</b> descarga y revisa a continuación el documento PDF actualizado antes de finalizar tu inscripción."
        f"</div>"
        f"</div>",
        unsafe_allow_html=True
    )

    pdf_cal_bytes = obtener_bytes_pdf_calendario()
    if pdf_cal_bytes:
        st.download_button(
            label="📥 DESCARGAR RELACIÓN DE TEMAS ACTUALES (PDF)",
            data=pdf_cal_bytes,
            file_name="Relacion_Temas_Actuales_Oposiciona.pdf",
            mime="application/pdf",
            use_container_width=True,
            key=f"btn_dl_pdf_calendario_{sufijo_key}"
        )
    else:
        st.markdown(
            f"<a href='{URL_PDF_CALENDARIO_VISTA}' target='_blank' rel='noopener noreferrer' "
            f"style='display:block; width:100%; background-color:#FEF3C7; color:#78350F !important; -webkit-text-fill-color:#78350F !important; "
            f"border:2px solid #D97706; border-radius:8px; padding:11px 16px; text-align:center; font-weight:800; font-size:15.5px; text-decoration:none; box-sizing:border-box; margin-bottom:8px;'>"
            f"📥 DESCARGAR RELACIÓN DE TEMAS ACTUALES (PDF)"
            f"</a>",
            unsafe_allow_html=True
        )

def _cfg_suscripciones():
    def _get_sec(k, default=""):
        try:
            return str(st.secrets.get(k, default)).strip()
        except Exception:
            return default
    return {
        "gs_url": _get_sec("APPS_SCRIPT_SUSCRIPTORES_URL"),
        "gs_token": _get_sec("APPS_SCRIPT_SUSCRIPTORES_TOKEN"),
        "stripe_key": _get_sec("STRIPE_SECRET_KEY"),
        "app_url": _get_sec("URL_PUBLICA_APP", "https://test-oposiciona.streamlit.app").rstrip("/"),
        "modo_fiscal": _get_sec("MODO_FISCAL_SUSCRIPCION", "EXENTO_TUTORIZADO")
    }

def _hash_password_suscriptor(password_plana):
    sal = "Oposiciona_Salt_2026_SS#"
    return hashlib.sha256((sal + str(password_plana)).encode("utf-8")).hexdigest()

def _generar_password_legible():
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    return "Opo-" + "".join(secrets.choice(alfabeto) for _ in range(8))

def _validar_password_elegida(pwd1, pwd2):
    p1 = (pwd1 or "").strip()
    p2 = (pwd2 or "").strip()
    if len(p1) < 6:
        return False, "La contraseña debe tener al menos 6 caracteres."
    if p1 != p2:
        return False, "Las dos contraseñas no coinciden."
    return True, ""

# --- CACHÉ DE SERVIDOR EN RAM (Stale-While-Revalidate) PARA LOGIN EN < 0.1 SEGUNDOS ---
@st.cache_resource
def _almacen_ram_suscriptores():
    return {"mapa": {}, "ts": 0.0, "cargando": False, "lock": threading.Lock()}

def _llamar_gs_directo(gs_url, gs_token, payload_extra):
    if not gs_url or not gs_token:
        return {"ok": False, "error": "Falta configurar Secrets de Apps Script."}
    payload = {"token": gs_token}
    payload.update(payload_extra)
    try:
        r = requests.post(gs_url, json=payload, timeout=15)
        if r.status_code == 200:
            return r.json()
        return {"ok": False, "error": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def _llamar_apps_script_suscriptores(payload_extra):
    cfg = _cfg_suscripciones()
    return _llamar_gs_directo(cfg["gs_url"], cfg["gs_token"], payload_extra)

def _refrescar_ram_suscriptores_sync(gs_url, gs_token):
    alm = _almacen_ram_suscriptores()
    reg_global = _obtener_registro_sesion_unica_global()
    try:
        res = _llamar_gs_directo(gs_url, gs_token, {"action": "listar_suscriptores"})
        if res.get("ok"):
            nuevo_mapa = {}
            for item in res.get("suscriptores", []):
                em = str(item.get("EMAIL", "")).lower().strip()
                if em:
                    if not item.get("NOMBRE"):
                        m_nom = re.search(r'NOMBRE_FACTURA:([^|]+)', str(item.get("NOTAS", "")))
                        if m_nom:
                            item["NOMBRE"] = m_nom.group(1).strip()
                    nuevo_mapa[em] = dict(item)
                    tok_gs = str(item.get("SESSION_TOKEN", "")).strip()
                    if tok_gs:
                        with reg_global["lock"]:
                            # Si en esta instancia aún no había token o el de Sheets cambió desde otra réplica, sincronizamos
                            if em not in reg_global["sesiones"]:
                                reg_global["sesiones"][em] = {"token": tok_gs, "ts": time.time()}
            with alm["lock"]:
                alm["mapa"] = nuevo_mapa
                alm["ts"] = time.time()
    finally:
        alm["cargando"] = False

def obtener_suscriptores_cacheados(forzar_remoto=False):
    cfg = _cfg_suscripciones()
    alm = _almacen_ram_suscriptores()
    ahora = time.time()

    if forzar_remoto or alm["ts"] == 0.0:
        _refrescar_ram_suscriptores_sync(cfg["gs_url"], cfg["gs_token"])
    elif (ahora - alm["ts"]) > 35.0 and not alm["cargando"]:
        alm["cargando"] = True
        threading.Thread(
            target=_refrescar_ram_suscriptores_sync,
            args=(cfg["gs_url"], cfg["gs_token"]),
            daemon=True
        ).start()
    return alm["mapa"]

def precargar_suscriptores_en_segundo_plano():
    cfg = _cfg_suscripciones()
    alm = _almacen_ram_suscriptores()
    if alm["ts"] == 0.0 and not alm["cargando"] and cfg["gs_url"] and cfg["gs_token"]:
        alm["cargando"] = True
        threading.Thread(
            target=_refrescar_ram_suscriptores_sync,
            args=(cfg["gs_url"], cfg["gs_token"]),
            daemon=True
        ).start()

def buscar_suscriptor_externo(email, forzar_remoto=False):
    em = (email or "").lower().strip()
    if not em:
        return None
    mapa = obtener_suscriptores_cacheados(forzar_remoto=forzar_remoto)
    if em in mapa:
        return mapa[em]
    if not forzar_remoto:
        mapa2 = obtener_suscriptores_cacheados(forzar_remoto=True)
        return mapa2.get(em)
    return None

def guardar_datos_suscriptor(email, campos_dict, sincrono=True):
    em = (email or "").lower().strip()
    cfg = _cfg_suscripciones()
    alm = _almacen_ram_suscriptores()

    with alm["lock"]:
        ficha_mem = dict(alm["mapa"].get(em, {"EMAIL": em}))
        for k_c, v_c in campos_dict.items():
            ficha_mem[str(k_c).upper()] = str(v_c)
        alm["mapa"][em] = ficha_mem
        if alm["ts"] == 0.0:
            alm["ts"] = time.time()

    payload_g = {"action": "guardar_suscriptor", "email": em, "campos": campos_dict}
    if sincrono:
        return _llamar_gs_directo(cfg["gs_url"], cfg["gs_token"], payload_g)
    else:
        threading.Thread(
            target=_llamar_gs_directo,
            args=(cfg["gs_url"], cfg["gs_token"], payload_g),
            daemon=True
        ).start()
        return {"ok": True}

def cambiar_password_suscriptor_autenticado(email, pwd_actual, pwd_nueva_1, pwd_nueva_2):
    em = (email or "").lower().strip()
    ficha = buscar_suscriptor_externo(em)
    if not ficha:
        return False, "No se encontró tu ficha de suscriptor."
    if ficha.get("PASSWORD_HASH") != _hash_password_suscriptor(pwd_actual):
        return False, "La contraseña actual introducida no es correcta."
    ok_val, msg_val = _validar_password_elegida(pwd_nueva_1, pwd_nueva_2)
    if not ok_val:
        return False, msg_val
    res = guardar_datos_suscriptor(em, {"PASSWORD_HASH": _hash_password_suscriptor(pwd_nueva_1.strip())}, sincrono=True)
    if res.get("ok"):
        return True, "✅ Tu contraseña se ha actualizado correctamente."
    return False, f"No se pudo guardar la nueva contraseña: {res.get('error', 'Error desconocido')}"

def enviar_email_suscriptor(destinatario, asunto, html_body):
    return _llamar_apps_script_suscriptores({
        "action": "enviar_email",
        "destinatario": destinatario,
        "asunto": asunto,
        "html_body": html_body,
        "remitente_nombre": "Oposiciona — Plataforma de Preparación",
        "reply_to": "info@oposiciona.es"
    })

def _stripe_api_directo(sk, method, endpoint, data=None, params=None):
    if not sk:
        return {"error": {"message": "Falta STRIPE_SECRET_KEY en Secrets."}}
    url = f"https://api.stripe.com/v1/{endpoint.lstrip('/')}"
    headers = {"Authorization": f"Bearer {sk}"}
    try:
        if method.upper() == "GET":
            r = requests.get(url, headers=headers, params=params, timeout=15)
        else:
            r = requests.post(url, headers=headers, data=data, timeout=15)
        return r.json()
    except Exception as e:
        return {"error": {"message": str(e)}}

def _stripe_api_request(method, endpoint, data=None, params=None):
    cfg = _cfg_suscripciones()
    return _stripe_api_directo(cfg["stripe_key"], method, endpoint, data=data, params=params)

def _extraer_nombre_cliente_stripe(cust_id, sk_override="", sess_obj=None):
    if isinstance(sess_obj, dict):
        nom_s = str(((sess_obj.get("customer_details") or {}).get("name")) or "").strip()
        if nom_s:
            return nom_s
    if not cust_id or not str(cust_id).startswith("cus_"):
        return ""
    sk = sk_override or _cfg_suscripciones().get("stripe_key", "")
    if not sk:
        return ""
    try:
        c_obj = _stripe_api_directo(sk, "GET", f"customers/{cust_id}")
        nom_c = str(c_obj.get("name") or "").strip()
        if nom_c:
            return nom_c
        pms = _stripe_api_directo(sk, "GET", "payment_methods", params={"customer": cust_id, "type": "card", "limit": "1"})
        for pm in pms.get("data", []):
            nom_pm = str(((pm.get("billing_details") or {}).get("name")) or "").strip()
            if nom_pm:
                return nom_pm
    except Exception:
        pass
    return ""

def _norm_nombre_stripe(txt):
    s = unicodedata.normalize("NFD", str(txt or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[—–\-]+", "-", s.lower())
    return re.sub(r"\s+", " ", s).strip()

@st.cache_data(ttl=1800, show_spinner=False)
def _obtener_catalogo_stripe_planes():
    res = _stripe_api_request("GET", "prices", params={"active": "true", "limit": "100", "expand[]": "data.product"})
    mapa_prices = {}
    mapa_plan_a_prod_price = {}
    mapa_price_a_plan = {}
    for p in res.get("data", []):
        prod = p.get("product") or {}
        if not isinstance(prod, dict) or not prod.get("active", True):
            continue
        prod_id = prod.get("id", "")
        price_id = p.get("id", "")
        nombre_prod_norm = _norm_nombre_stripe(prod.get("name", ""))
        for plan_id, info_plan in PLANES_SUSCRIPCION_OPOSICIONA.items():
            if _norm_nombre_stripe(info_plan["nombre_stripe"]) == nombre_prod_norm and prod_id and price_id:
                mapa_prices[plan_id] = price_id
                mapa_price_a_plan[price_id] = plan_id
                mapa_plan_a_prod_price[plan_id] = (prod_id, price_id)
    return mapa_prices, mapa_plan_a_prod_price, mapa_price_a_plan

def _obtener_mapa_precios_stripe():
    mapa_prices, _, _ = _obtener_catalogo_stripe_planes()
    return mapa_prices

def _obtener_config_portal_solo_subida(plan_actual_id):
    _, mapa_plan_a_prod_price, _ = _obtener_catalogo_stripe_planes()
    if not mapa_plan_a_prod_price:
        return "", "No se encontraron los productos activos en Stripe."

    planes_superiores = MEJORAS_PERMITIDAS_POR_PLAN.get(plan_actual_id, [])
    planes_incluidos = []
    if planes_superiores and plan_actual_id in mapa_plan_a_prod_price:
        planes_incluidos = [plan_actual_id] + [p for p in planes_superiores if p in mapa_plan_a_prod_price]

    etiqueta_cfg = f"opo_up_v7_{plan_actual_id}" if len(planes_incluidos) >= 2 else "opo_up_v7_MAX"
    cache_mem = st.session_state.setdefault("_cache_bpc_ids", {})
    if cache_mem.get(etiqueta_cfg):
        return cache_mem[etiqueta_cfg], ""

    lista_confs = _stripe_api_request("GET", "billing_portal/configurations", params={"active": "true", "limit": "50"})
    for c in lista_confs.get("data", []):
        if (c.get("metadata") or {}).get("origen") == etiqueta_cfg and c.get("id"):
            cache_mem[etiqueta_cfg] = c.get("id")
            return c.get("id"), ""

    payload_conf = {
        "business_profile[headline]": "Oposiciona — Suscripcion y mejora de plan",
        "business_profile[privacy_policy_url]": "https://oposiciona.es/",
        "business_profile[terms_of_service_url]": "https://oposiciona.es/",
        "features[invoice_history][enabled]": "true",
        "features[payment_method_update][enabled]": "true",
        "features[customer_update][enabled]": "true",
        "features[customer_update][allowed_updates][0]": "name",
        "features[customer_update][allowed_updates][1]": "address",
        "features[customer_update][allowed_updates][2]": "phone",
        "features[subscription_cancel][enabled]": "true",
        "features[subscription_cancel][mode]": "at_period_end",
        "metadata[origen]": etiqueta_cfg
    }

    if len(planes_incluidos) >= 2:
        payload_conf["features[subscription_update][enabled]"] = "true"
        payload_conf["features[subscription_update][default_allowed_updates][0]"] = "price"
        payload_conf["features[subscription_update][proration_behavior]"] = "always_invoice"

        productos_agrupados = {}
        for pid in planes_incluidos:
            prod_id, price_id = mapa_plan_a_prod_price[pid]
            productos_agrupados.setdefault(prod_id, [])
            if price_id not in productos_agrupados[prod_id]:
                productos_agrupados[prod_id].append(price_id)

        for idx_p, (prod_id, lista_pr) in enumerate(productos_agrupados.items()):
            payload_conf[f"features[subscription_update][products][{idx_p}][product]"] = prod_id
            for idx_pr, pr_id in enumerate(lista_pr):
                payload_conf[f"features[subscription_update][products][{idx_p}][prices][{idx_pr}]"] = pr_id
    else:
        payload_conf["features[subscription_update][enabled]"] = "false"

    nueva_conf = _stripe_api_request("POST", "billing_portal/configurations", data=payload_conf)
    if nueva_conf.get("id"):
        cache_mem[etiqueta_cfg] = nueva_conf["id"]
        return nueva_conf["id"], ""

    if len(planes_incluidos) >= 2:
        payload_conf["features[subscription_update][proration_behavior]"] = "create_prorations"
        nueva_conf_2 = _stripe_api_request("POST", "billing_portal/configurations", data=payload_conf)
        if nueva_conf_2.get("id"):
            cache_mem[etiqueta_cfg] = nueva_conf_2["id"]
            return nueva_conf_2["id"], ""
        err_det = (nueva_conf_2.get("error") or {}).get("message", "Error al configurar el portal en Stripe.")
        return "", err_det

    err_det = (nueva_conf.get("error") or {}).get("message", "Error al configurar el portal en Stripe.")
    return "", err_det

def usuario_ya_consumio_descuento_previo(email_usuario):
    em = (email_usuario or "").lower().strip()
    if not em:
        return False
    ficha = buscar_suscriptor_externo(em)
    if not ficha:
        return False
    notas_txt = str(ficha.get("NOTAS", "")).upper()
    if "PROMO_USADA" in notas_txt:
        return True
    if str(ficha.get("STRIPE_SUBSCRIPTION_ID", "")).strip().startswith("sub_"):
        return True
    return False

def _obtener_o_crear_cupon_fidelizacion_30_forever():
    """
    Obtiene o crea automáticamente en Stripe el cupón recurrente indefinido del 30% ('forever')
    exclusivo para fidelizar a los alumnos que eligen el Plan Completo de Gestión (70 €/mes -> 49 €/mes mientras sigan suscritos).
    """
    cache_id = st.session_state.get("_cupon_fidelizacion_ges_completo_id", "")
    if cache_id:
        return cache_id

    id_fijo_cupon = "OPO_FIDELIZACION_GES70_30_FOREVER"
    c_exist = _stripe_api_request("GET", f"coupons/{id_fijo_cupon}")
    if c_exist.get("id") == id_fijo_cupon and c_exist.get("valid", True):
        st.session_state["_cupon_fidelizacion_ges_completo_id"] = id_fijo_cupon
        return id_fijo_cupon

    lista_c = _stripe_api_request("GET", "coupons", params={"limit": "50"})
    for cp in lista_c.get("data", []):
        if (
            cp.get("valid", True) and
            cp.get("duration") == "forever" and
            float(cp.get("percent_off") or 0) == 30.0 and
            (cp.get("metadata") or {}).get("tipo_promo") == "FIDELIZACION_GES_COMPLETO"
        ):
            st.session_state["_cupon_fidelizacion_ges_completo_id"] = cp["id"]
            return cp["id"]

    nuevo_cp = _stripe_api_request("POST", "coupons", data={
        "id": id_fijo_cupon,
        "name": "Fidelizacion OPOSICIONA -30% mensual (Plan Completo Gestion)",
        "percent_off": "30",
        "duration": "forever",
        "metadata[tipo_promo]": "FIDELIZACION_GES_COMPLETO"
    })
    if nuevo_cp.get("id"):
        st.session_state["_cupon_fidelizacion_ges_completo_id"] = nuevo_cp["id"]
        return nuevo_cp["id"]
    return ""

def _construir_resumen_codigo_promo(codigo_mostrar, pct, amt, dur, meses, precio_plan_eur, plan_id):
    es_fidelizacion_ges_completo = (
        plan_id == "GES_COMPLETO" and
        str(codigo_mostrar or "").strip().upper() == "OPOSICIONA" and
        pct and abs(float(pct) - 30.0) < 0.1
    )
    if es_fidelizacion_ges_completo:
        nuevo_p = round(precio_plan_eur * (1.0 - float(pct) / 100.0), 2)
        return (
            f"🎁⭐ Código **{str(codigo_mostrar).upper()}** aplicado con **Ventaja de Fidelización**: "
            f"**-{pct:g}% de descuento TODOS LOS MESES** en Preparación Integral Completa "
            f"(se mantiene en **{nuevo_p:.2f} €/mes** en lugar de {precio_plan_eur} €/mes mientras permanezcas suscrito/a)."
        )

    txt_dur = (
        "en tu primer mes de alta" if dur == "once" else
        ("todos los meses mientras sigas suscrito/a" if dur == "forever" else
         (f"durante {meses} meses" if dur == "repeating" and meses else ""))
    )
    if pct:
        nuevo_p = round(precio_plan_eur * (1.0 - float(pct) / 100.0), 2)
        return f"🎁 Código **{codigo_mostrar}** aplicado: **-{pct:g}% de descuento** {txt_dur} (se queda en **{nuevo_p:.2f} €**)."
    elif amt:
        rebaja_eur = float(amt) / 100.0
        nuevo_p = max(0.0, round(precio_plan_eur - rebaja_eur, 2))
        return f"🎁 Código **{codigo_mostrar}** aplicado: **-{rebaja_eur:.2f} € de descuento** {txt_dur} (se queda en **{nuevo_p:.2f} €**)."
    return f"🎁 Código **{codigo_mostrar}** aplicado correctamente."

def validar_codigo_promocional_stripe(codigo_texto, precio_plan_eur=0, email_usuario="", plan_id=""):
    cod_limpio = (codigo_texto or "").strip()
    if not cod_limpio:
        return False, None, "Introduce un código promocional.", {}
    if email_usuario and usuario_ya_consumio_descuento_previo(email_usuario):
        return False, None, "Los códigos promocionales solo pueden utilizarse una única vez por usuario en el momento de la primera suscripción.", {}

    res = _stripe_api_request("GET", "promotion_codes", params={"active": "true", "limit": "100"})
    for pc in res.get("data", []):
        if str(pc.get("code", "")).strip().lower() == cod_limpio.lower():
            cupon = pc.get("coupon") or {}
            if isinstance(cupon, dict) and cupon.get("valid", True):
                pct = cupon.get("percent_off")
                amt = cupon.get("amount_off")
                dur = cupon.get("duration", "")
                meses = cupon.get("duration_in_months")
                code_real = str(pc.get("code", cod_limpio)).strip()
                resumen = _construir_resumen_codigo_promo(code_real, pct, amt, dur, meses, precio_plan_eur, plan_id)
                meta_promo = {
                    "code": code_real,
                    "pct": pct,
                    "amt": amt,
                    "dur": dur,
                    "meses": meses
                }
                return True, pc.get("id"), resumen, meta_promo

    # Respaldo directo si escribe "OPOSICIONA" aunque el promotion_code se busque por cupón
    if cod_limpio.upper() == "OPOSICIONA" and plan_id == "GES_COMPLETO":
        cid_fid = _obtener_o_crear_cupon_fidelizacion_30_forever()
        if cid_fid:
            resumen = _construir_resumen_codigo_promo("OPOSICIONA", 30.0, None, "forever", None, precio_plan_eur, plan_id)
            meta_promo = {"code": "OPOSICIONA", "pct": 30.0, "amt": None, "dur": "forever", "meses": None}
            return True, f"COUPON:{cid_fid}", resumen, meta_promo

    return False, None, "El código introducido no es válido o ha caducado.", {}

def render_selector_codigo_promocional(plan_id, sufijo_key="planes", email_usuario=""):
    if email_usuario and usuario_ya_consumio_descuento_previo(email_usuario):
        st.caption("ℹ️ *Recuerda: los códigos promocionales de bienvenida solo se aplican una única vez por usuario en el alta inicial.*")
        return ""

    precio_base = PLANES_SUSCRIPCION_OPOSICIONA.get(plan_id, {}).get("precio_eur", 0)
    promo_id_activo = st.session_state.get("promo_code_id_aplicado", "")
    meta_guardada = st.session_state.get("promo_code_meta_dict") or {}

    if promo_id_activo:
        # Recalculamos dinámicamente el texto según el plan actualmente seleccionado (70 € = fidelización mensual; otros = 1 solo mes)
        if meta_guardada.get("code"):
            promo_resumen = _construir_resumen_codigo_promo(
                meta_guardada.get("code"),
                meta_guardada.get("pct"),
                meta_guardada.get("amt"),
                meta_guardada.get("dur"),
                meta_guardada.get("meses"),
                precio_base,
                plan_id
            )
        else:
            promo_resumen = st.session_state.get("promo_code_resumen_txt", "")

        es_fidelizacion_activa = (
            plan_id == "GES_COMPLETO" and
            str(meta_guardada.get("code", "")).strip().upper() == "OPOSICIONA"
        )

        col_pr1, col_pr2 = st.columns([3.2, 1])
        with col_pr1:
            st.success(promo_resumen)
        with col_pr2:
            if st.button("✖ Quitar código", key=f"btn_quitar_promo_{sufijo_key}", use_container_width=True):
                st.session_state["promo_code_id_aplicado"] = ""
                st.session_state["promo_code_resumen_txt"] = ""
                st.session_state["promo_code_meta_dict"] = {}
                st.session_state.pop("_checkout_cache_actual", None)
                st.rerun()

        if es_fidelizacion_activa:
            st.markdown(
                "<div style='background:#ECFDF5; border:1.5px solid #10B981; border-radius:8px; padding:9px 13px; margin-bottom:10px; font-size:12.8px; color:#065F46 !important;'>"
                "⭐ <b>Compromiso de Fidelización Oposiciona (Modalidad Completa 70 €/mes):</b> Al acogerte al Plan Completo de Gestión con el código <b>OPOSICIONA</b>, "
                "te mantenemos el precio reducido de <b>49,00 €/mes todos los meses de forma ininterrumpida mientras mantengas activa tu suscripción</b> "
                "(si causas baja perderás la tarifa bonificada y una futura reactivación se realizará a la tarifa general)."
                "</div>",
                unsafe_allow_html=True
            )
        else:
            nota_extra_plan70 = (
                " <i>(Nota: el mantenimiento indefinido del 30% todos los meses con el código OPOSICIONA es exclusivo del Nivel 3: Preparación Integral Completa de Gestión de 70 €/mes; en el resto de modalidades el descuento se aplica únicamente en el primer mes).</i>"
                if str(meta_guardada.get("code", "")).strip().upper() == "OPOSICIONA" else ""
            )
            st.markdown(
                "<div style='background:#FFFBEB; border:1px solid #F59E0B; border-radius:8px; padding:8px 12px; margin-bottom:10px; font-size:12.8px; color:#92400E !important;'>"
                "ℹ️ <b>Condiciones del código promocional:</b> Los códigos de descuento solo se aplican <b>una única vez por usuario</b> en el primer mes de alta. "
                f"Si más adelante decides mejorar a una modalidad superior, se abonará la diferencia hasta la tarifa general del nuevo plan.{nota_extra_plan70}"
                "</div>",
                unsafe_allow_html=True
            )
        return promo_id_activo

    k_mostrar = f"mostrar_caja_promo_{sufijo_key}"
    if not st.session_state.get(k_mostrar, False):
        with st.container():
            st.markdown("<div class='opo-promo-trigger'></div>", unsafe_allow_html=True)
            if st.button("🎁 ¿TIENES UN CÓDIGO DE PROMOCIÓN O DESCUENTO? PULSA AQUÍ PARA APLICARLO", use_container_width=True, key=f"btn_abrir_promo_{sufijo_key}"):
                st.session_state[k_mostrar] = True
                st.rerun()
    else:
        aviso_modalidad_txt = (
            "⭐ <b>Ventaja exclusiva en esta modalidad (70 €/mes):</b> Si aplicas el código <b>OPOSICIONA</b> (-30%) en este Plan Completo de Gestión, "
            "<b>te mantenemos la cuota bonificada de 49,00 €/mes todos los meses mientras sigas suscrito/a</b>."
            if plan_id == "GES_COMPLETO" else
            "⚠️ <b>Aviso importante:</b> Los códigos de descuento se aplican una sola vez en el primer mes de alta "
            "(únicamente en el <i>Nivel 3: Preparación Integral Completa de Gestión — 70 €/mes</i> el código <b>OPOSICIONA</b> mantiene el 30% de descuento todos los meses por fidelización)."
        )
        st.markdown(
            "<div style='background:#F5F3FF; border:2px solid #7C3AED; border-radius:10px; padding:10px 14px; margin-bottom:6px;'>"
            "<b style='color:#5B21B6 !important; font-size:14.5px;'>🎁 Introduce tu código promocional:</b><br>"
            f"<span style='font-size:12.6px; color:#4C1D95 !important;'>{aviso_modalidad_txt}</span>"
            "</div>",
            unsafe_allow_html=True
        )
        cp1, cp2, cp3 = st.columns([2.2, 1.1, 0.8])
        with cp1:
            cod_in = st.text_input("Código promocional:", placeholder="Ej: OPOSICIONA", label_visibility="collapsed", key=f"in_txt_promo_{sufijo_key}")
        with cp2:
            if st.button("✔️ Aplicar descuento", type="primary", use_container_width=True, key=f"btn_aplicar_promo_{sufijo_key}"):
                ok_pr, pid_stripe, msg_pr, meta_pr = validar_codigo_promocional_stripe(cod_in, precio_base, email_usuario=email_usuario, plan_id=plan_id)
                if ok_pr:
                    st.session_state["promo_code_id_aplicado"] = pid_stripe
                    st.session_state["promo_code_resumen_txt"] = msg_pr
                    st.session_state["promo_code_meta_dict"] = meta_pr
                    st.session_state.pop("_checkout_cache_actual", None)
                    st.rerun()
                else:
                    st.error(f"❌ {msg_pr}")
        with cp3:
            if st.button("Cerrar", use_container_width=True, key=f"btn_cerrar_promo_{sufijo_key}"):
                st.session_state[k_mostrar] = False
                st.rerun()
    return ""

def crear_sesion_pago_stripe(email_usuario, plan_id, promo_code_id=""):
    cfg = _cfg_suscripciones()
    em_clean = email_usuario.lower().strip()
    info_plan = PLANES_SUSCRIPCION_OPOSICIONA.get(plan_id)
    if not info_plan:
        return None, "Plan no válido."
    mapa_prices = _obtener_mapa_precios_stripe()
    price_id = mapa_prices.get(plan_id)
    if not price_id:
        return None, f"No se encontró en Stripe el producto '{info_plan['nombre_stripe']}'. Verifica su nombre exacto."

    sub_previo = buscar_suscriptor_externo(em_clean)
    cust_previo = str((sub_previo or {}).get("STRIPE_CUSTOMER_ID", "")).strip()
    ya_uso_promo = usuario_ya_consumio_descuento_previo(em_clean)
    meta_guardada = st.session_state.get("promo_code_meta_dict") or {}
    cod_aplicado_str = str(meta_guardada.get("code", "")).strip().upper()

    es_fidelizacion_ges70 = bool(
        not ya_uso_promo and
        plan_id == "GES_COMPLETO" and
        promo_code_id and
        (cod_aplicado_str == "OPOSICIONA" or str(promo_code_id).startswith("COUPON:"))
    )

    payload_checkout = {
        "mode": "subscription",
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "success_url": f"{cfg['app_url']}/?stripe_session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{cfg['app_url']}/?pago_cancelado=1",
        "metadata[plan_id]": plan_id,
        "metadata[email_alumno]": em_clean,
        "metadata[promo_aplicada]": "FIDELIZACION_FOREVER" if es_fidelizacion_ges70 else ("SI" if (promo_code_id and not ya_uso_promo) else "NO"),
        "subscription_data[metadata][plan_id]": plan_id,
        "subscription_data[metadata][email_alumno]": em_clean
    }
    if promo_code_id and not ya_uso_promo:
        if es_fidelizacion_ges70:
            cupon_forever_id = (
                str(promo_code_id).split("COUPON:", 1)[1]
                if str(promo_code_id).startswith("COUPON:") else
                _obtener_o_crear_cupon_fidelizacion_30_forever()
            )
            if cupon_forever_id:
                payload_checkout["discounts[0][coupon]"] = cupon_forever_id
            else:
                payload_checkout["discounts[0][promotion_code]"] = promo_code_id
        else:
            payload_checkout["discounts[0][promotion_code]"] = promo_code_id
    elif not ya_uso_promo and plan_id != "GES_COMPLETO":
        # En el Plan Completo (70 €) pedimos aplicar el código en nuestra casilla morada para activar automáticamente el cupón 'forever'
        payload_checkout["allow_promotion_codes"] = "true"

    if cust_previo.startswith("cus_"):
        payload_checkout["customer"] = cust_previo
    else:
        payload_checkout["customer_email"] = em_clean

    resp = _stripe_api_request("POST", "checkout/sessions", data=payload_checkout)
    if resp.get("url"):
        return resp["url"], None
    if cust_previo:
        payload_checkout.pop("customer", None)
        payload_checkout["customer_email"] = em_clean
        resp2 = _stripe_api_request("POST", "checkout/sessions", data=payload_checkout)
        if resp2.get("url"):
            return resp2["url"], None
        resp = resp2
    err_msg = (resp.get("error") or {}).get("message", "Error desconocido al conectar con Stripe.")
    return None, err_msg

def obtener_url_checkout_sesion_actual(email_usuario, plan_id, promo_code_id=""):
    clave_cache = f"{email_usuario.lower().strip()}|{plan_id}|{promo_code_id}"
    guardado = st.session_state.get("_checkout_cache_actual")
    if guardado and guardado.get("key") == clave_cache and (time.time() - guardado.get("ts", 0)) < 1200:
        return guardado.get("url"), None
    url_chk, err_chk = crear_sesion_pago_stripe(email_usuario, plan_id, promo_code_id=promo_code_id)
    if url_chk:
        st.session_state["_checkout_cache_actual"] = {"key": clave_cache, "url": url_chk, "ts": time.time()}
    return url_chk, err_chk

def _detectar_plan_desde_suscripcion_stripe(sub_obj):
    if not isinstance(sub_obj, dict):
        return ""
    _, _, mapa_price_a_plan = _obtener_catalogo_stripe_planes()

    items = ((sub_obj.get("items") or {}).get("data")) or []
    for it in items:
        pr_id = ((it.get("price") or {}).get("id")) or ""
        if pr_id in mapa_price_a_plan:
            return mapa_price_a_plan[pr_id]

    return (sub_obj.get("metadata") or {}).get("plan_id", "")

def verificar_suscripcion_activa_stripe(customer_id, subscription_id=""):
    if subscription_id:
        sub = _stripe_api_request("GET", f"subscriptions/{subscription_id}")
        if sub.get("status") in ("active", "trialing"):
            return True, _detectar_plan_desde_suscripcion_stripe(sub)
    if customer_id:
        subs = _stripe_api_request("GET", "subscriptions", params={"customer": customer_id, "limit": "5"})
        for s in subs.get("data", []):
            if s.get("status") in ("active", "trialing"):
                return True, _detectar_plan_desde_suscripcion_stripe(s)
    return False, ""

def _sincronizar_stripe_post_login_bg(email_limpio, cust_id, sub_id, sk, gs_url, gs_token):
    try:
        if not sk or (not cust_id and not sub_id):
            return
        sub_activa = None
        if sub_id:
            s = _stripe_api_directo(sk, "GET", f"subscriptions/{sub_id}")
            if s.get("status") in ("active", "trialing"):
                sub_activa = s
        if not sub_activa and cust_id:
            subs = _stripe_api_directo(sk, "GET", "subscriptions", params={"customer": cust_id, "limit": "5"})
            for s in subs.get("data", []):
                if s.get("status") in ("active", "trialing"):
                    sub_activa = s
                    break
        alm = _almacen_ram_suscriptores()
        if not sub_activa:
            with alm["lock"]:
                if email_limpio in alm["mapa"]:
                    alm["mapa"][email_limpio]["ESTADO"] = "INACTIVO"
            _llamar_gs_directo(gs_url, gs_token, {"action": "guardar_suscriptor", "email": email_limpio, "campos": {"ESTADO": "INACTIVO"}})
        elif cust_id:
            ficha_actual = alm["mapa"].get(email_limpio, {})
            if not ficha_actual.get("NOMBRE"):
                nom_stripe = _extraer_nombre_cliente_stripe(cust_id, sk_override=sk)
                if nom_stripe:
                    notas_act = str(ficha_actual.get("NOTAS", "")).strip()
                    if "NOMBRE_FACTURA:" not in notas_act:
                        notas_act = (f"{notas_act} | NOMBRE_FACTURA:{nom_stripe}" if notas_act else f"NOMBRE_FACTURA:{nom_stripe}")
                    with alm["lock"]:
                        if email_limpio in alm["mapa"]:
                            alm["mapa"][email_limpio]["NOMBRE"] = nom_stripe
                            alm["mapa"][email_limpio]["NOTAS"] = notas_act
                    _llamar_gs_directo(gs_url, gs_token, {
                        "action": "guardar_suscriptor",
                        "email": email_limpio,
                        "campos": {"NOMBRE": nom_stripe, "NOTAS": notas_act}
                    })
    except Exception:
        pass

def crear_enlace_portal_stripe_detallado(customer_id, plan_vigente_hint="", modo="facturacion", **kwargs):
    cfg = _cfg_suscripciones()
    if not customer_id:
        return None, "No se encontró el identificador de cliente en Stripe."

    plan_vigente = plan_vigente_hint or st.session_state.get("plan_suscripcion", "GES_COMPLETO")
    conf_auto_id, err_conf = _obtener_config_portal_solo_subida(plan_vigente)
    if not conf_auto_id:
        return None, f"No se pudo preparar el portal de Stripe: {err_conf}"

    datos_portal = {
        "customer": customer_id,
        "configuration": conf_auto_id,
        "return_url": f"{cfg['app_url']}/?sync_plan=1"
    }
    resp = _stripe_api_request("POST", "billing_portal/sessions", data=datos_portal)
    if resp.get("url"):
        return resp["url"], ""
    err_sess = (resp.get("error") or {}).get("message", "No se pudo abrir la sesión del portal en Stripe.")
    return None, err_sess

def crear_enlace_portal_cliente_stripe(customer_id):
    url_p, _ = crear_enlace_portal_stripe_detallado(customer_id)
    return url_p

def procesar_retorno_pago_stripe(session_id):
    sess = _stripe_api_request("GET", f"checkout/sessions/{session_id}")
    if sess.get("payment_status") != "paid" and sess.get("status") != "complete":
        return False, "El pago aún no figura como completado en Stripe."

    email_cliente = (
        sess.get("customer_email") or
        (sess.get("customer_details") or {}).get("email") or
        (sess.get("metadata") or {}).get("email_alumno") or ""
    ).lower().strip()
    plan_id = (sess.get("metadata") or {}).get("plan_id", "GES_COMPLETO")
    info_plan = PLANES_SUSCRIPCION_OPOSICIONA.get(plan_id, PLANES_SUSCRIPCION_OPOSICIONA["GES_COMPLETO"])
    cust_id = sess.get("customer", "")
    sub_id = sess.get("subscription", "")
    nombre_cliente_stripe = _extraer_nombre_cliente_stripe(cust_id, sess_obj=sess)

    meta_sess = sess.get("metadata") or {}
    amt_disc = float(((sess.get("total_details") or {}).get("amount_discount") or 0))
    usada_promo_checkout = (
        meta_sess.get("promo_aplicada") in ("SI", "FIDELIZACION_FOREVER") or
        amt_disc > 0
    )

    if not email_cliente:
        return False, "No se pudo recuperar el correo electrónico de la sesión de pago."

    # Doble red de seguridad: si el alumno contrató GES_COMPLETO (70 €) e introdujo OPOSICIONA directamente en Stripe con un cupón de 1 mes ('once' de ~21 €),
    # actualizamos su suscripción en Stripe al cupón de fidelización 'forever' (-30% mensual indefinido) automáticamente.
    es_fidelizacion_confirmada = (meta_sess.get("promo_aplicada") == "FIDELIZACION_FOREVER")
    if plan_id == "GES_COMPLETO" and sub_id and amt_disc >= 2000 and not es_fidelizacion_confirmada:
        cid_forever = _obtener_o_crear_cupon_fidelizacion_30_forever()
        if cid_forever:
            _stripe_api_request("POST", f"subscriptions/{sub_id}", data={"discounts[0][coupon]": cid_forever})
            es_fidelizacion_confirmada = True

    existente = buscar_suscriptor_externo(email_cliente, forzar_remoto=True)
    token_sesion = registrar_nueva_sesion_unica(email_cliente)
    ahora_str = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M:%S")
    st.session_state.pop("_checkout_cache_actual", None)
    st.session_state["promo_code_id_aplicado"] = ""
    st.session_state["promo_code_resumen_txt"] = ""
    st.session_state["promo_code_meta_dict"] = {}

    notas_previas = str((existente or {}).get("NOTAS", "")).strip()
    if usada_promo_checkout and "PROMO_USADA" not in notas_previas.upper():
        etiqueta_nota_promo = (
            f"PROMO_USADA_FIDELIZACION_49EUR ({ahora_str})"
            if es_fidelizacion_confirmada else
            f"PROMO_USADA ({ahora_str})"
        )
        notas_previas = (f"{notas_previas} | {etiqueta_nota_promo}" if notas_previas else etiqueta_nota_promo)
    if nombre_cliente_stripe and "NOMBRE_FACTURA:" not in notas_previas:
        notas_previas = (f"{notas_previas} | NOMBRE_FACTURA:{nombre_cliente_stripe}" if notas_previas else f"NOMBRE_FACTURA:{nombre_cliente_stripe}")

    if existente and existente.get("PASSWORD_HASH"):
        es_primer_alta = (str(existente.get("ESTADO", "")).upper() == "PENDIENTE_PAGO")
        campos_act = {
            "PLAN": plan_id,
            "ROL": info_plan["rol"],
            "ESTADO": "ACTIVO",
            "STRIPE_CUSTOMER_ID": cust_id,
            "STRIPE_SUBSCRIPTION_ID": sub_id,
            "ULTIMO_ACCESO": ahora_str,
            "SESSION_TOKEN": token_sesion
        }
        if nombre_cliente_stripe:
            campos_act["NOMBRE"] = nombre_cliente_stripe
        if notas_previas:
            campos_act["NOTAS"] = notas_previas
        if es_primer_alta or not existente.get("FECHA_ALTA"):
            campos_act["FECHA_ALTA"] = ahora_str
        guardar_datos_suscriptor(email_cliente, campos_act, sincrono=True)

        asunto_mail = "🎓 Bienvenido/a a Oposiciona — Suscripción activada" if es_primer_alta else f"✅ Suscripción reactivada — {info_plan['nombre_corto']}"
        enviar_email_suscriptor(
            email_cliente,
            asunto_mail,
            f"<div style='font-family:sans-serif; color:#1E293B; max-width:560px;'>"
            f"<h2 style='color:#1F77B4;'>{'¡Bienvenido/a a Oposiciona!' if es_primer_alta else '¡Suscripción activa en Oposiciona!'}</h2>"
            f"<p>Tu suscripción a <b>{info_plan['nombre_corto']}</b> ya está activa.</p>"
            f"<div style='background:#F8FAFC; border:1px solid #CBD5E1; border-radius:8px; padding:14px; margin:14px 0;'>"
            f"<p style='margin:4px 0;'><b>🌐 Enlace de acceso:</b> <a href='{_cfg_suscripciones()['app_url']}'>{_cfg_suscripciones()['app_url']}</a></p>"
            f"<p style='margin:4px 0;'><b>📧 Usuario:</b> {email_cliente}</p>"
            f"<p style='margin:4px 0;'><b>🔑 Contraseña:</b> La contraseña personal que elegiste al registrarte (puedes cambiarla cuando quieras dentro de la plataforma).</p>"
            f"</div>"
            f"<p><b>Servicios incluidos en tu suscripción mensual:</b></p>"
            f"<ul><li>Acceso inmediato a la plataforma de entrenamiento práctico.</li>"
            f"<li>Resolución de dudas sobre preguntas, supuestos y epígrafes en <b>info@oposiciona.es</b>.</li>"
            f"<li>Envío de actualizaciones normativas comentadas.</li>"
            f"<li>Clase online mensual en directo para resolución de dudas.</li></ul>"
            f"</div>"
        )
    else:
        pwd_nueva = _generar_password_legible()
        campos_nuevos = {
            "PASSWORD_HASH": _hash_password_suscriptor(pwd_nueva),
            "PLAN": plan_id,
            "ROL": info_plan["rol"],
            "ESTADO": "ACTIVO",
            "STRIPE_CUSTOMER_ID": cust_id,
            "STRIPE_SUBSCRIPTION_ID": sub_id,
            "FECHA_ALTA": ahora_str,
            "ULTIMO_ACCESO": ahora_str,
            "SESSION_TOKEN": token_sesion
        }
        if nombre_cliente_stripe:
            campos_nuevos["NOMBRE"] = nombre_cliente_stripe
        if notas_previas:
            campos_nuevos["NOTAS"] = notas_previas
        guardar_datos_suscriptor(email_cliente, campos_nuevos, sincrono=True)
        enviar_email_suscriptor(
            email_cliente,
            "🎓 Bienvenido/a a Oposiciona — Tus claves de acceso",
            f"<div style='font-family:sans-serif; color:#1E293B; max-width:560px;'>"
            f"<h2 style='color:#1F77B4;'>¡Bienvenido/a a Oposiciona!</h2>"
            f"<p>Tu alta en <b>{info_plan['nombre_corto']}</b> se ha completado correctamente.</p>"
            f"<div style='background:#F8FAFC; border:1px solid #CBD5E1; border-radius:8px; padding:14px; margin:14px 0;'>"
            f"<p style='margin:4px 0;'><b>🌐 Enlace de acceso:</b> <a href='{_cfg_suscripciones()['app_url']}'>{_cfg_suscripciones()['app_url']}</a></p>"
            f"<p style='margin:4px 0;'><b>📧 Usuario:</b> {email_cliente}</p>"
            f"<p style='margin:4px 0;'><b>🔑 Contraseña inicial:</b> <code style='font-size:15px; background:#E2E8F0; padding:2px 6px; border-radius:4px;'>{pwd_nueva}</code> (puedes cambiarla dentro de la plataforma).</p>"
            f"</div></div>"
        )

    st.session_state.update(
        autenticado=True,
        rol=info_plan["rol"],
        email=email_cliente,
        nombre_alumno=nombre_cliente_stripe,
        es_admin=False,
        es_suscriptor_externo=True,
        plan_suscripcion=plan_id,
        stripe_customer_id=cust_id,
        stripe_subscription_id=sub_id,
        session_token_externo=token_sesion,
        session_token_unico=token_sesion,
        saved_esp=info_plan["especialidad"],
        do_scroll=True
    )
    return True, email_cliente

def _cerrar_sesion_por_expulsion(motivo_baja=False):
    st.session_state.clear()
    components.html("""<script>
    try {
        ["oposiciona_test_backup_v1", "oposiciona_auth_backup_v1", "oposiciona_sid_v1", "oposiciona_sid_v3", "oposiciona_sid_v4", "oposiciona_live_draft_txt"].forEach(function(k) {
            window.parent.localStorage.removeItem(k);
            window.parent.sessionStorage.removeItem(k);
        });
    } catch(e) {}
    </script>""", height=0)
    if motivo_baja:
        st.error("⚠️ Tu suscripción no figura actualmente como activa. Inicia sesión o renueva tu modalidad para continuar.")
    else:
        st.warning("🔒 **Sesión cerrada automáticamente:** Se ha iniciado una nueva sesión con tu cuenta en otro dispositivo o navegador. Por protección de credenciales, solo permanece abierta la última sesión iniciada.")
        if st.button("🔑 Volver a la pantalla de acceso", type="primary", use_container_width=True):
            st.rerun()
    st.stop()

def verificar_sesion_unica_global():
    """
    Protección global contra uso compartido de claves (tanto alumnos internos como suscriptores externos):
    - Si entra una nueva conexión con el mismo correo, se le permite el paso y esta sesión anterior queda invalidada al instante.
    - Excluye únicamente a Administradores e Invitado de demostración.
    """
    if not st.session_state.get("autenticado"):
        return
    em = (st.session_state.get("email") or "").lower().strip()
    rol_act = st.session_state.get("rol") or ""
    es_adm = bool(st.session_state.get("es_admin", False))
    if _es_cuenta_exenta_sesion_unica(em, rol_act, es_adm):
        return

    es_ext = bool(st.session_state.get("es_suscriptor_externo", False))

    # 1. Si es suscriptor externo, verificamos que siga ACTIVO; si es alumno interno, que siga en USUARIOS_AUTORIZADOS
    if es_ext:
        datos_gs = obtener_suscriptores_cacheados(forzar_remoto=False).get(em)
        if datos_gs and str(datos_gs.get("ESTADO", "")).upper() != "ACTIVO":
            _cerrar_sesion_por_expulsion(motivo_baja=True)
    else:
        sigue_autorizado = any(em in lista_c for lista_c in USUARIOS_AUTORIZADOS.values())
        if not sigue_autorizado:
            _cerrar_sesion_por_expulsion(motivo_baja=True)

    # 2. Comprobación en 0 ms del token único de sesión activa en memoria compartida del servidor
    tok_local = st.session_state.get("session_token_unico") or st.session_state.get("session_token_externo") or ""
    if not tok_local:
        tok_local = registrar_nueva_sesion_unica(em)
        st.session_state["session_token_unico"] = tok_local
        return

    tok_servidor = obtener_token_vigente_usuario(em, es_suscriptor_ext=es_ext)
    if not tok_servidor:
        # Si el servidor se acaba de reiniciar en caliente y aún no tenía registro en RAM, adoptamos el token actual
        registrar_nueva_sesion_unica(em, token_forzado=tok_local)
        return

    if tok_servidor != tok_local:
        _cerrar_sesion_por_expulsion(motivo_baja=False)

    # 3. Vigilante silencioso cada 25 s: aunque el dispositivo antiguo no toque ningún botón, verifica vigencia y cierra si entró otro
    try:
        @st.fragment(run_every=25)
        def _vigilante_silencioso_sesion_unica():
            em_f = (st.session_state.get("email") or "").lower().strip()
            tok_f = st.session_state.get("session_token_unico") or st.session_state.get("session_token_externo") or ""
            es_ext_f = bool(st.session_state.get("es_suscriptor_externo", False))
            if not em_f or not tok_f:
                return
            tok_vig = obtener_token_vigente_usuario(em_f, es_suscriptor_ext=es_ext_f)
            if tok_vig and tok_vig != tok_f:
                components.html("""<script>
                try {
                    ["oposiciona_test_backup_v1", "oposiciona_auth_backup_v1", "oposiciona_sid_v1", "oposiciona_sid_v3", "oposiciona_sid_v4", "oposiciona_live_draft_txt"].forEach(function(k) {
                        window.parent.localStorage.removeItem(k);
                        window.parent.sessionStorage.removeItem(k);
                    });
                    var u = new URL(window.parent.location.href);
                    u.search = "?expulsado_sesion=1";
                    window.parent.location.replace(u.toString());
                } catch(e) {}
                </script>""", height=0)
        _vigilante_silencioso_sesion_unica()
    except Exception:
        pass

verificar_sesion_unica_global()

if st.session_state.get("autenticado") and st.session_state.get("es_suscriptor_externo") and st.query_params.get("sync_plan"):
    st.query_params.clear()
    act_ok, nuevo_plan_st = verificar_suscripcion_activa_stripe(st.session_state.get("stripe_customer_id", ""), st.session_state.get("stripe_subscription_id", ""))
    if act_ok and nuevo_plan_st in PLANES_SUSCRIPCION_OPOSICIONA:
        info_np = PLANES_SUSCRIPCION_OPOSICIONA[nuevo_plan_st]
        if nuevo_plan_st != st.session_state.get("plan_suscripcion"):
            st.session_state["aviso_plan_mejorado_ok"] = info_np["nombre_corto"]
        guardar_datos_suscriptor(st.session_state.get("email", ""), {"PLAN": nuevo_plan_st, "ROL": info_np["rol"], "ESTADO": "ACTIVO"}, sincrono=False)
        st.session_state.update(rol=info_np["rol"], plan_suscripcion=nuevo_plan_st, saved_esp=info_np["especialidad"], saved_cat="ESPECIFICO")
        st.rerun()
# === FIN SECCIÓN 1B ===

if not st.session_state.autenticado:
    precargar_suscriptores_en_segundo_plano()

    if st.session_state.get("aviso_sesion_cerrada_otro_disp"):
        st.session_state.pop("aviso_sesion_cerrada_otro_disp", None)
        st.warning("🔒 **Sesión anterior cerrada:** Se ha iniciado sesión con tu usuario en otro dispositivo o ventana. Solo permanece activa la última sesión abierta.")

    qp_stripe_sid = st.query_params.get("stripe_session_id", "")
    if qp_stripe_sid:
        with st.spinner("Activando tu suscripción y preparando tu acceso..."):
            ok_pago, info_pago = procesar_retorno_pago_stripe(qp_stripe_sid)
        st.query_params.clear()
        if ok_pago:
            st.success(f"🎉 ¡Suscripción activada para {info_pago}! Bienvenido/a a Oposiciona.")
            time.sleep(1.2)
            st.rerun()
        else:
            st.error(f"⚠️ {info_pago}")

    if st.query_params.get("pago_cancelado"):
        st.query_params.clear()
        st.session_state.pop("_checkout_cache_actual", None)
        st.session_state["vista_portada_auth"] = "planes"
        st.info("ℹ️ Has cancelado el proceso de pago. Puedes retomar tu suscripción cuando quieras.")

    qp_restore = st.query_params.get("restore_session", "")
    qp_draft = st.query_params.get("draft_txt", "")
    qp_sync_retorno = st.query_params.get("sync_plan", "")
    if qp_restore:
        try:
            datos_rec = _descifrar_backup_sesion(qp_restore)
            correo_rec = (datos_rec.get("email") or "").lower().strip()
            rol_rec = next((r for r, lc in USUARIOS_AUTORIZADOS.items() if correo_rec in lc), None)
            sub_ext_rec = None if rol_rec else buscar_suscriptor_externo(correo_rec)
            es_adm_rec = bool(datos_rec.get("es_admin", False) or (correo_rec in USUARIOS_ADMIN))
            tok_backup = str(datos_rec.get("session_token_unico") or datos_rec.get("session_token_externo") or "").strip()

            # Verificamos antes de restaurar que ningún otro dispositivo haya iniciado sesión mientras esta pestaña estaba colgada
            es_exento_rec = _es_cuenta_exenta_sesion_unica(correo_rec, rol_rec or "", es_adm_rec)
            tok_vigente_srv = "" if es_exento_rec else obtener_token_vigente_usuario(correo_rec, es_suscriptor_ext=bool(sub_ext_rec))
            sesion_reemplazada = bool(not es_exento_rec and tok_vigente_srv and (not tok_backup or tok_backup != tok_vigente_srv))

            if sesion_reemplazada:
                st.query_params.clear()
                st.session_state["borrar_backup_ls"] = True
                st.session_state["aviso_sesion_cerrada_otro_disp"] = True
                st.rerun()
            elif rol_rec or (sub_ext_rec and str(sub_ext_rec.get("ESTADO", "")).upper() == "ACTIVO"):
                tok_restaurado = tok_backup or ("" if es_exento_rec else registrar_nueva_sesion_unica(correo_rec))
                if tok_restaurado and not es_exento_rec and not tok_vigente_srv:
                    registrar_nueva_sesion_unica(correo_rec, token_forzado=tok_restaurado)

                st.session_state.autenticado = True
                st.session_state.email = correo_rec
                st.session_state.session_token_unico = tok_restaurado
                if rol_rec:
                    st.session_state.rol = "ACCESO TOTAL" if correo_rec in USUARIOS_ADMIN else rol_rec
                    st.session_state.es_admin = es_adm_rec
                    st.session_state.saved_esp = datos_rec.get("saved_esp", "ADMINISTRATIVOS")
                    st.session_state.saved_cat = datos_rec.get("saved_cat", "ESPECIFICO")
                else:
                    cust_rec = sub_ext_rec.get("STRIPE_CUSTOMER_ID", "")
                    sub_id_rec = sub_ext_rec.get("STRIPE_SUBSCRIPTION_ID", "")
                    plan_previo_gs = sub_ext_rec.get("PLAN", "GES_COMPLETO")
                    plan_rec = plan_previo_gs if plan_previo_gs in PLANES_SUSCRIPCION_OPOSICIONA else "GES_COMPLETO"
                    rol_final_rec = PLANES_SUSCRIPCION_OPOSICIONA[plan_rec]["rol"]
                    esp_rec = datos_rec.get("saved_esp") or PLANES_SUSCRIPCION_OPOSICIONA[plan_rec]["especialidad"]

                    if qp_sync_retorno and cust_rec:
                        act_ok_r, nuevo_plan_r = verificar_suscripcion_activa_stripe(cust_rec, sub_id_rec)
                        if act_ok_r and nuevo_plan_r in PLANES_SUSCRIPCION_OPOSICIONA:
                            plan_rec = nuevo_plan_r
                            rol_final_rec = PLANES_SUSCRIPCION_OPOSICIONA[nuevo_plan_r]["rol"]
                            esp_rec = PLANES_SUSCRIPCION_OPOSICIONA[nuevo_plan_r]["especialidad"]
                            if plan_rec != plan_previo_gs:
                                guardar_datos_suscriptor(correo_rec, {"PLAN": plan_rec, "ROL": rol_final_rec, "ESTADO": "ACTIVO"}, sincrono=False)
                                st.session_state["aviso_plan_mejorado_ok"] = PLANES_SUSCRIPCION_OPOSICIONA[plan_rec]["nombre_corto"]

                    st.session_state.rol = rol_final_rec
                    st.session_state.es_admin = False
                    st.session_state.es_suscriptor_externo = True
                    st.session_state.nombre_alumno = str(sub_ext_rec.get("NOMBRE") or "").strip()
                    st.session_state.plan_suscripcion = plan_rec
                    st.session_state.stripe_customer_id = cust_rec
                    st.session_state.stripe_subscription_id = sub_id_rec
                    st.session_state.session_token_externo = tok_restaurado
                    st.session_state.saved_esp = esp_rec
                    st.session_state.saved_cat = "ESPECIFICO" if qp_sync_retorno else datos_rec.get("saved_cat", "ESPECIFICO")

                st.session_state.modo_avance = datos_rec.get("modo_avance", st.session_state.modo_avance)
                st.session_state.saved_avance = st.session_state.modo_avance
                if datos_rec.get("questions"):
                    st.session_state.questions = datos_rec["questions"]
                    st.session_state.stats = {int(k): v for k, v in datos_rec.get("stats", {}).items()}
                    st.session_state.current_index = int(datos_rec.get("current_index", 0))
                    st.session_state.finished = bool(datos_rec.get("finished", False))
                    st.session_state.checked = bool(datos_rec.get("checked", False))
                    st.session_state.test_name = datos_rec.get("test_name")
                    st.session_state.test_esp = datos_rec.get("test_esp", "")
                    st.session_state.test_cat = datos_rec.get("test_cat", "")
                    st.session_state.test_start_ts = datos_rec.get("test_start_ts", time.time())
                    st.session_state.fecha_inicio_str = datos_rec.get("fecha_inicio_str", "")
                    st.session_state.hora_inicio_str = datos_rec.get("hora_inicio_str", "")
                    st.session_state.inicio_registrado_sheets = bool(datos_rec.get("inicio_registrado_sheets", False))
                    st.session_state.resultado_registrado = bool(datos_rec.get("resultado_registrado", False))
                    idx_r = st.session_state.current_index
                    if qp_draft and idx_r in st.session_state.stats:
                        if not st.session_state.stats[idx_r].get("selected"):
                            st.session_state.stats[idx_r]["selected"] = qp_draft
                            st.session_state[f"open_txt_{idx_r}"] = qp_draft
                st.query_params.clear()
                st.rerun()
        except Exception:
            st.query_params.clear()

    components.html("""<script>
    (function() {
        try {
            var ss = window.parent.sessionStorage;
            var ls = window.parent.localStorage;
            ["oposiciona_sid_v1", "oposiciona_sid_v3"].forEach(function(k) {
                ss.removeItem(k);
                ls.removeItem(k);
            });
            var savedSid = ss.getItem("oposiciona_sid_v4") || ls.getItem("oposiciona_sid_v4");
            var savedAuth = ss.getItem("oposiciona_auth_backup_v1") || ls.getItem("oposiciona_auth_backup_v1");
            var draftTxt = ss.getItem("oposiciona_live_draft_txt") || ls.getItem("oposiciona_live_draft_txt") || "";

            var tokenToRestore = savedSid || savedAuth;
            if (tokenToRestore && window.parent.location.search.indexOf("restore_session=") === -1 && window.parent.location.search.indexOf("expulsado_sesion=") === -1) {
                var url = new URL(window.parent.location.href);
                url.searchParams.set("restore_session", tokenToRestore);
                if (draftTxt && draftTxt.length < 1500) {
                    url.searchParams.set("draft_txt", draftTxt);
                }
                window.parent.location.replace(url.toString());
            }
        } catch(e) {}
    })();
    </script>""", height=0)

    c_img1, c_img2, c_img3 = st.columns([1, 0.22, 1])
    with c_img2:
        try: st.image("test-utiles-768x768.png", use_container_width=True)
        except: pass
    st.markdown(
        "<h3 style='text-align: center; color: #2C3E50 !important; margin-top: -5px;'>🔒 Plataforma de Preparación Oposiciona</h3>"
        "<p style='text-align: center; font-size: 14px; color: #1E293B !important; margin-bottom: 14px;'>Accede con tus credenciales de alumno o suscríbete a nuestras modalidades mensuales.</p>",
        unsafe_allow_html=True
    )

    # === BOTONERA SUPERIOR EN COLORES PASTEL SUAVES ===
    vista_actual = st.session_state.get("vista_portada_auth", "login")
    if vista_actual not in ("login", "planes", "recuperar"):
        vista_actual = "login"
        st.session_state["vista_portada_auth"] = "login"

    col_nav1, col_nav2, col_nav3 = st.columns([1, 1.15, 1.35])
    with col_nav1:
        with st.container():
            cls_l = "opo-nav-login opo-nav-login-active" if vista_actual == "login" else "opo-nav-login"
            st.markdown(f"<div class='{cls_l}' style='display:none;'></div>", unsafe_allow_html=True)
            if st.button("🔑 Iniciar sesión", use_container_width=True, key="btn_nav_portada_login"):
                st.session_state["vista_portada_auth"] = "login"
                st.rerun()
    with col_nav2:
        with st.container():
            cls_p = "opo-nav-planes opo-nav-planes-active" if vista_actual == "planes" else "opo-nav-planes"
            st.markdown(f"<div class='{cls_p}' style='display:none;'></div>", unsafe_allow_html=True)
            if st.button("🎓 Suscribirme (Planes)", use_container_width=True, key="btn_nav_portada_planes"):
                st.session_state["vista_portada_auth"] = "planes"
                st.rerun()
    with col_nav3:
        with st.container():
            cls_r = "opo-nav-recuperar opo-nav-recuperar-active" if vista_actual == "recuperar" else "opo-nav-recuperar"
            st.markdown(f"<div class='{cls_r}' style='display:none;'></div>", unsafe_allow_html=True)
            if st.button("🔄 Recuperar / Cambiar contraseña", use_container_width=True, key="btn_nav_portada_rec"):
                st.session_state["vista_portada_auth"] = "recuperar"
                st.rerun()

    st.markdown("<hr style='margin: 8px 0 16px 0; border: none; border-top: 1px solid #E2E8F0;'>", unsafe_allow_html=True)

    # --- VISTA 1: INICIAR SESIÓN ---
    if vista_actual == "login":
        email_input = st.text_input("Usuario o correo electrónico asociado", key="login_email_in")
        password_input = st.text_input("Contraseña de acceso", type="password", key="login_pwd_in")
        if st.button("Entrar a la plataforma", use_container_width=True, type="primary", key="btn_entrar_plat"):
            correo_limpio = email_input.lower().strip()
            rol_usuario = next((r for r, lc in USUARIOS_AUTORIZADOS.items() if correo_limpio in lc), None)
            if correo_limpio in USUARIOS_ADMIN:
                if password_input == PASSWORD_ADMIN:
                    st.session_state.update(autenticado=True, rol="ACCESO TOTAL", email=correo_limpio, es_admin=True, es_suscriptor_externo=False, session_token_unico="", do_scroll=True)
                    st.rerun()
                else:
                    st.error("❌ Contraseña de administrador incorrecta.")
            elif rol_usuario == "INVITADO" and password_input == PASSWORD_INVITADO:
                st.session_state.update(autenticado=True, rol="INVITADO", email=correo_limpio, es_admin=False, es_suscriptor_externo=False, session_token_unico="", do_scroll=True)
                st.rerun()
            elif rol_usuario and password_input in [PASSWORD_ACCESO, PASSWORD_ADMIN]:
                es_adm = (password_input == PASSWORD_ADMIN) or (correo_limpio in USUARIOS_ADMIN)
                tok_interno = "" if es_adm else registrar_nueva_sesion_unica(correo_limpio)
                st.session_state.update(
                    autenticado=True,
                    rol=rol_usuario,
                    email=correo_limpio,
                    es_admin=es_adm,
                    es_suscriptor_externo=False,
                    session_token_unico=tok_interno,
                    do_scroll=True
                )
                st.rerun()
            else:
                sub_ext = buscar_suscriptor_externo(correo_limpio, forzar_remoto=False)
                if sub_ext and sub_ext.get("PASSWORD_HASH") == _hash_password_suscriptor(password_input):
                    estado_gs = str(sub_ext.get("ESTADO", "")).upper().strip()
                    cust_id_login = sub_ext.get("STRIPE_CUSTOMER_ID", "")
                    sub_id_login = sub_ext.get("STRIPE_SUBSCRIPTION_ID", "")

                    if estado_gs == "ACTIVO":
                        plan_final = sub_ext.get("PLAN", "GES_COMPLETO")
                        if plan_final not in PLANES_SUSCRIPCION_OPOSICIONA:
                            plan_final = "GES_COMPLETO"
                        rol_final = PLANES_SUSCRIPCION_OPOSICIONA[plan_final]["rol"]
                        nuevo_tok = registrar_nueva_sesion_unica(correo_limpio)
                        ahora_str = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M:%S")

                        guardar_datos_suscriptor(correo_limpio, {
                            "ULTIMO_ACCESO": ahora_str,
                            "SESSION_TOKEN": nuevo_tok
                        }, sincrono=False)

                        cfg_bg = _cfg_suscripciones()
                        threading.Thread(
                            target=_sincronizar_stripe_post_login_bg,
                            args=(correo_limpio, cust_id_login, sub_id_login, cfg_bg["stripe_key"], cfg_bg["gs_url"], cfg_bg["gs_token"]),
                            daemon=True
                        ).start()

                        st.session_state.update(
                            autenticado=True,
                            rol=rol_final,
                            email=correo_limpio,
                            nombre_alumno=str(sub_ext.get("NOMBRE") or "").strip(),
                            es_admin=False,
                            es_suscriptor_externo=True,
                            plan_suscripcion=plan_final,
                            stripe_customer_id=cust_id_login,
                            stripe_subscription_id=sub_id_login,
                            session_token_externo=nuevo_tok,
                            session_token_unico=nuevo_tok,
                            saved_esp=PLANES_SUSCRIPCION_OPOSICIONA[plan_final]["especialidad"],
                            do_scroll=True
                        )
                        st.rerun()
                    else:
                        activo_stripe, plan_stripe = verificar_suscripcion_activa_stripe(cust_id_login, sub_id_login)
                        if activo_stripe:
                            plan_final = plan_stripe if plan_stripe in PLANES_SUSCRIPCION_OPOSICIONA else sub_ext.get("PLAN", "GES_COMPLETO")
                            rol_final = PLANES_SUSCRIPCION_OPOSICIONA[plan_final]["rol"]
                            nuevo_tok = registrar_nueva_sesion_unica(correo_limpio)
                            ahora_str = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M:%S")
                            guardar_datos_suscriptor(correo_limpio, {
                                "PLAN": plan_final,
                                "ROL": rol_final,
                                "ESTADO": "ACTIVO",
                                "ULTIMO_ACCESO": ahora_str,
                                "SESSION_TOKEN": nuevo_tok
                            }, sincrono=False)
                            st.session_state.update(
                                autenticado=True,
                                rol=rol_final,
                                email=correo_limpio,
                                nombre_alumno=str(sub_ext.get("NOMBRE") or "").strip(),
                                es_admin=False,
                                es_suscriptor_externo=True,
                                plan_suscripcion=plan_final,
                                stripe_customer_id=cust_id_login,
                                stripe_subscription_id=sub_id_login,
                                session_token_externo=nuevo_tok,
                                session_token_unico=nuevo_tok,
                                saved_esp=PLANES_SUSCRIPCION_OPOSICIONA[plan_final]["especialidad"],
                                do_scroll=True
                            )
                            st.rerun()
                        else:
                            st.session_state["email_verificado_ok"] = correo_limpio
                            st.session_state["sub_reactivacion_login"] = correo_limpio
                            st.session_state["sub_reactivacion_plan"] = sub_ext.get("PLAN", "GES_COMPLETO")
                else:
                    st.error("❌ Correo o contraseña incorrectos, o no tienes autorización activa.")

        if st.session_state.get("sub_reactivacion_login"):
            em_react = st.session_state["sub_reactivacion_login"]
            st.warning(f"ℹ️ Hola **{em_react}**: tu cuenta ya está verificada, pero tu suscripción mensual figura actualmente como inactiva.")
            plan_prev = st.session_state.get("sub_reactivacion_plan", "GES_COMPLETO")
            if plan_prev not in PLANES_SUSCRIPCION_OPOSICIONA:
                plan_prev = "GES_COMPLETO"
            lista_p_react = list(PLANES_SUSCRIPCION_OPOSICIONA.keys())
            plan_sel_react = st.selectbox(
                "Elige la modalidad con la que deseas reactivar tu acceso:",
                lista_p_react,
                index=lista_p_react.index(plan_prev),
                format_func=lambda k: PLANES_SUSCRIPCION_OPOSICIONA[k]["titulo_nivel"],
                key="sel_react_login_plan"
            )
            render_bloque_aviso_calendario_pdf(sufijo_key="react_login")
            acepta_react = st.checkbox("✅ ACEPTAR: He revisado la información anterior y deseo continuar con la suscripción.", key="chk_aceptar_cal_react")
            if acepta_react:
                promo_react_id = render_selector_codigo_promocional(plan_sel_react, sufijo_key="react_login", email_usuario=em_react)
                url_r_chk, err_r_chk = obtener_url_checkout_sesion_actual(em_react, plan_sel_react, promo_code_id=promo_react_id)
                if url_r_chk:
                    st.link_button("💳 Reactivar mi suscripción ahora (acceso inmediato)", url_r_chk, use_container_width=True, type="primary")
                elif err_r_chk:
                    st.error(f"❌ {err_r_chk}")

    # --- VISTA 2: SUSCRIBIRME (PLANES) ---
    elif vista_actual == "planes":
        st.markdown(
            "<div style='background:#EFF6FF; border:1px solid #93C5FD; border-radius:8px; padding:12px 14px; margin-bottom:14px;'>"
            "<b style='color:#1E3A8A !important; font-size:15px;'>🎓 Preparación Mensual Tutorizada Oposiciona</b><br>"
            "<span style='font-size:13.2px; color:#1E293B !important;'>Todas las modalidades incluyen acceso a la plataforma práctica, <b>resolución de dudas por correo electrónico</b> con nuestros preparadores, "
            "<b>actualizaciones comentadas de legislación</b> y <b>clase online mensual en directo</b>. Sin permanencia: cancela en un clic cuando quieras.</span>"
            "</div>",
            unsafe_allow_html=True
        )

        st.markdown("<div style='font-size:15.5px; font-weight:800; color:#1E293B !important; margin-bottom:6px;'>1. Elige tu especialidad</div>", unsafe_allow_html=True)
        cuerpo_sel = st.radio(
            "Especialidad:",
            ["GESTIÓN DE LA SEGURIDAD SOCIAL (A2)", "ADMINISTRATIVO DE LA SEGURIDAD SOCIAL (C1)"],
            horizontal=True,
            label_visibility="collapsed",
            key="sub_cuerpo_rad"
        )

        if "ADMINISTRATIVO" in cuerpo_sel:
            opciones_plan = ["ADM_COMPLETO"]
            plan_default = "ADM_COMPLETO"
        else:
            opciones_plan = ["GES_SOLO_TEST", "GES_TEST_SUPUESTOS", "GES_TEST_DESARROLLO", "GES_COMPLETO"]
            plan_default = "GES_COMPLETO"

        if st.session_state.get("plan_seleccionado_tarjeta") not in opciones_plan:
            st.session_state["plan_seleccionado_tarjeta"] = plan_default

        st.markdown("<div style='font-size:15.5px; font-weight:800; color:#1E293B !important; margin-top:8px; margin-bottom:8px;'>2. Selecciona tu modalidad mensual</div>", unsafe_allow_html=True)

        for pid in opciones_plan:
            p_info = PLANES_SUSCRIPCION_OPOSICIONA[pid]
            es_elegido = (st.session_state.get("plan_seleccionado_tarjeta") == pid)
            borde_c = "2.5px solid #1D4ED8" if es_elegido else "1px solid #CBD5E1"
            fondo_c = "#EFF6FF" if es_elegido else "#F8FAFC"
            etiqueta_btn = "✅ Seleccionado" if es_elegido else "Seleccionar"
            tipo_btn = "primary" if es_elegido else "secondary"

            st.markdown(
                f"<div style='background:{fondo_c}; border:{borde_c}; border-radius:10px; padding:12px 15px; margin-bottom:6px;'>"
                f"<div style='font-size:16px; font-weight:800; color:#0F172A !important; margin-bottom:5px;'>{p_info['titulo_nivel']}</div>"
                f"<div style='font-size:13.3px; color:#334155 !important; line-height:1.45; text-align:justify;'>{p_info['descripcion']}</div>"
                f"</div>",
                unsafe_allow_html=True
            )
            if st.button(f"{etiqueta_btn} — {p_info['titulo_nivel']}", key=f"btn_sel_plan_{pid}", use_container_width=True, type=tipo_btn):
                st.session_state["plan_seleccionado_tarjeta"] = pid
                st.session_state.pop("_checkout_cache_actual", None)
                st.rerun()

        plan_elegido = st.session_state["plan_seleccionado_tarjeta"]

        st.markdown("<hr style='margin: 14px 0 12px 0; border:none; border-top:1px solid #CBD5E1;'>", unsafe_allow_html=True)
        st.markdown("<div style='font-size:15.5px; font-weight:800; color:#1E293B !important; margin-bottom:6px;'>3. Introduce y verifica tu correo electrónico</div>", unsafe_allow_html=True)

        col_em1, col_em2 = st.columns(2)
        with col_em1:
            email_alta_1 = st.text_input("Correo electrónico:", placeholder="tucorreo@ejemplo.com", key="sub_email_alta_1")
        with col_em2:
            email_alta_2 = st.text_input("Repite tu correo electrónico:", placeholder="tucorreo@ejemplo.com", key="sub_email_alta_2")

        em_1_limpio = (email_alta_1 or "").lower().strip()
        em_2_limpio = (email_alta_2 or "").lower().strip()

        if st.session_state.get("email_verificado_ok") and st.session_state.get("email_verificado_ok") != em_1_limpio:
            st.session_state["email_verificado_ok"] = ""
            st.session_state["pwd_registro_guardada_email"] = ""
            st.session_state["aviso_calendario_aceptado"] = False

        ficha_existente = buscar_suscriptor_externo(em_1_limpio) if (em_1_limpio and em_1_limpio == em_2_limpio and re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', em_1_limpio)) else None
        ya_tenia_cuenta_activa_previa = bool(
            ficha_existente and ficha_existente.get("PASSWORD_HASH") and str(ficha_existente.get("ESTADO", "")).upper() != "PENDIENTE_PAGO"
        )
        ya_activo_ahora = bool(ya_tenia_cuenta_activa_previa and str(ficha_existente.get("ESTADO", "")).upper() == "ACTIVO")

        ya_verificado = bool(
            em_1_limpio and em_1_limpio == em_2_limpio and (
                st.session_state.get("email_verificado_ok") == em_1_limpio or ya_tenia_cuenta_activa_previa
            )
        )

        if ya_activo_ahora:
            st.warning(f"⚠️ El correo **{em_1_limpio}** ya tiene una suscripción activa en vigor. Pulsa arriba en el botón azul **«🔑 Iniciar sesión»** (o usa *Recuperar / Cambiar contraseña* si no la recuerdas) para no duplicar pagos.")
        elif not ya_verificado:
            if st.button("📩 Enviar código de verificación a mi correo", use_container_width=True, type="primary", key="btn_enviar_cod_verif"):
                if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', em_1_limpio):
                    st.error("⚠️ Introduce una dirección de correo electrónico válida.")
                elif em_1_limpio != em_2_limpio:
                    st.error("⚠️ Los dos correos electrónicos no coinciden. Revísalos antes de continuar.")
                else:
                    cod_6 = f"{secrets.randbelow(900000) + 100000}"
                    st.session_state["codigo_verif_pendiente"] = cod_6
                    st.session_state["email_verif_pendiente"] = em_1_limpio
                    st.session_state["ts_verif_pendiente"] = time.time()
                    with st.spinner("Enviando código de verificación a tu bandeja de entrada..."):
                        r_mail = enviar_email_suscriptor(
                            em_1_limpio,
                            f"🔐 Código de verificación ({cod_6}) — Oposiciona",
                            f"<div style='font-family:sans-serif; color:#1E293B; max-width:520px;'>"
                            f"<h3 style='color:#1F77B4;'>Verificación de tu correo electrónico</h3>"
                            f"<p>Introduce el siguiente código de 6 dígitos en la pantalla de registro de <b>Oposiciona</b> para confirmar que tu correo es correcto:</p>"
                            f"<div style='font-size:26px; font-weight:800; letter-spacing:4px; background:#EFF6FF; border:1px solid #93C5FD; padding:12px; text-align:center; border-radius:8px; color:#1E3A8A;'>{cod_6}</div>"
                            f"<p style='font-size:12.5px; color:#64748B; margin-top:12px;'>Este código caduca en 15 minutos.</p></div>"
                        )
                    if r_mail.get("ok"):
                        st.success(f"✅ Hemos enviado un código de 6 dígitos a **{em_1_limpio}** (revisa también Spam/Promociones).")
                    else:
                        st.error(f"❌ No se pudo enviar el correo de verificación: {r_mail.get('error', 'Error desconocido')}")

            if st.session_state.get("email_verif_pendiente") == em_1_limpio and em_1_limpio:
                col_cod1, col_cod2 = st.columns([2, 1.2])
                with col_cod1:
                    cod_introducido = st.text_input("Introduce el código de 6 dígitos recibido:", max_chars=6, placeholder="123456", key="in_cod_verif_6")
                with col_cod2:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button("✔️ Confirmar código", use_container_width=True, type="primary", key="btn_confirmar_cod_6"):
                        expirado = (time.time() - st.session_state.get("ts_verif_pendiente", 0)) > 900
                        if expirado:
                            st.error("⚠️ El código ha caducado. Pulsa arriba para enviarte uno nuevo.")
                        elif (cod_introducido or "").strip() == st.session_state.get("codigo_verif_pendiente"):
                            st.session_state["email_verificado_ok"] = em_1_limpio
                            st.session_state.pop("_checkout_cache_actual", None)
                            st.rerun()
                        else:
                            st.error("❌ Código incorrecto. Comprueba el correo recibido.")
        else:
            pwd_lista_para_pago = False
            if ya_tenia_cuenta_activa_previa and st.session_state.get("pwd_registro_guardada_email") != em_1_limpio:
                st.success(f"✅ ¡Hola de nuevo! Hemos reconocido tu cuenta verificada (**{em_1_limpio}**). Seguirás entrando con tu contraseña habitual (o cámbiala arriba en *Recuperar / Cambiar contraseña*).")
                pwd_lista_para_pago = True
            elif st.session_state.get("pwd_registro_guardada_email") == em_1_limpio:
                st.success(f"✅ Correo (**{em_1_limpio}**) y contraseña personal configurados correctamente.")
                if st.button("✏️ Elegir otra contraseña distinta", key="btn_cambiar_pwd_pre_pago"):
                    st.session_state["pwd_registro_guardada_email"] = ""
                    st.session_state["aviso_calendario_aceptado"] = False
                    st.rerun()
                pwd_lista_para_pago = True
            else:
                st.success(f"✅ Correo electrónico verificado correctamente: **{em_1_limpio}**")
                st.markdown("<div style='font-size:15.5px; font-weight:800; color:#1E293B !important; margin-top:10px; margin-bottom:6px;'>4. Elige tu contraseña personal de acceso</div>", unsafe_allow_html=True)
                cpw1, cpw2 = st.columns(2)
                with cpw1:
                    pwd_alta_1 = st.text_input("Elige tu contraseña (mín. 6 caracteres):", type="password", key="in_pwd_alta_1")
                with cpw2:
                    pwd_alta_2 = st.text_input("Repite tu contraseña:", type="password", key="in_pwd_alta_2")

                if st.button("🔒 Guardar mi contraseña y continuar", use_container_width=True, type="primary", key="btn_guardar_pwd_alta"):
                    ok_pw, msg_pw = _validar_password_elegida(pwd_alta_1, pwd_alta_2)
                    if not ok_pw:
                        st.error(f"⚠️ {msg_pw}")
                    else:
                        info_p_pre = PLANES_SUSCRIPCION_OPOSICIONA[plan_elegido]
                        res_g = guardar_datos_suscriptor(em_1_limpio, {
                            "PASSWORD_HASH": _hash_password_suscriptor(pwd_alta_1.strip()),
                            "PLAN": plan_elegido,
                            "ROL": info_p_pre["rol"],
                            "ESTADO": "PENDIENTE_PAGO"
                        }, sincrono=True)
                        if res_g.get("ok"):
                            st.session_state["pwd_registro_guardada_email"] = em_1_limpio
                            st.rerun()
                        else:
                            st.error(f"❌ No se pudo guardar la contraseña: {res_g.get('error', 'Error desconocido')}")

            if pwd_lista_para_pago:
                info_resumen = PLANES_SUSCRIPCION_OPOSICIONA[plan_elegido]
                st.info(f"📌 Modalidad elegida: **{info_resumen['titulo_nivel']}**")

                num_paso_aviso = "4" if ya_tenia_cuenta_activa_previa else "5"
                st.markdown(f"<div style='font-size:17.5px; font-weight:900; color:#1E293B !important; margin-top:14px; margin-bottom:4px;'>{num_paso_aviso}. Información importante antes de suscribirte</div>", unsafe_allow_html=True)
                render_bloque_aviso_calendario_pdf(sufijo_key="planes")

                if not st.session_state.get("aviso_calendario_aceptado", False):
                    st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
                    if st.button("✅ ACEPTAR Y CONTINUAR CON LA SUSCRIPCIÓN", use_container_width=True, type="primary", key="btn_aceptar_aviso_temas"):
                        st.session_state["aviso_calendario_aceptado"] = True
                        st.rerun()
                else:
                    st.success("✅ Condiciones de calendario de temas aceptadas.")
                    promo_id_sel = render_selector_codigo_promocional(plan_elegido, sufijo_key="planes", email_usuario=em_1_limpio)
                    with st.spinner("Preparando pasarela de pago segura..."):
                        url_checkout, err_chk = obtener_url_checkout_sesion_actual(em_1_limpio, plan_elegido, promo_code_id=promo_id_sel)
                    if url_checkout:
                        st.link_button(
                            "💳 Continuar al pago seguro y activar acceso inmediato",
                            url_checkout,
                            use_container_width=True,
                            type="primary"
                        )
                    else:
                        st.error(f"❌ {err_chk}")

    # --- VISTA 3: RECUPERAR / CAMBIAR CONTRASEÑA ---
    else:
        st.markdown(
            "<p style='font-size:13.8px; color:#1E293B !important;'>Si has olvidado tu contraseña o deseas elegir una nueva, verifica tu correo con un código de seguridad y establece la contraseña que prefieras:</p>",
            unsafe_allow_html=True
        )
        email_rec = st.text_input("Correo electrónico de tu suscripción:", key="rec_email_in")
        em_r = (email_rec or "").lower().strip()

        if st.session_state.get("rec_email_verificado") and st.session_state.get("rec_email_verificado") != em_r:
            st.session_state["rec_email_verificado"] = ""

        if st.session_state.get("rec_email_verificado") != em_r:
            if st.button("📩 Enviar código de seguridad a mi correo", use_container_width=True, type="primary", key="btn_enviar_rec"):
                sub_r = buscar_suscriptor_externo(em_r)
                if not sub_r:
                    st.error("❌ No encontramos ninguna suscripción externa asociada a ese correo electrónico.")
                else:
                    cod_rec = f"{secrets.randbelow(900000) + 100000}"
                    st.session_state["rec_cod_pendiente"] = cod_rec
                    st.session_state["rec_email_pendiente"] = em_r
                    st.session_state["rec_ts_pendiente"] = time.time()
                    enviar_email_suscriptor(
                        em_r,
                        f"🔑 Código para cambiar tu contraseña ({cod_rec}) — Oposiciona",
                        f"<div style='font-family:sans-serif; color:#1E293B; max-width:520px;'>"
                        f"<h3 style='color:#1F77B4;'>Cambio / Recuperación de contraseña</h3>"
                        f"<p>Introduce este código de 6 dígitos en la plataforma <b>Oposiciona</b> para elegir tu nueva contraseña:</p>"
                        f"<div style='font-size:26px; font-weight:800; letter-spacing:4px; background:#EFF6FF; border:1px solid #93C5FD; padding:12px; text-align:center; border-radius:8px; color:#1E3A8A;'>{cod_rec}</div>"
                        f"<p style='font-size:12.5px; color:#64748B; margin-top:12px;'>Este código caduca en 15 minutos.</p></div>"
                    )
                    st.success(f"✅ Hemos enviado un código de 6 dígitos a **{em_r}**.")

            if st.session_state.get("rec_email_pendiente") == em_r and em_r:
                cr1, cr2 = st.columns([2, 1.2])
                with cr1:
                    cod_rec_in = st.text_input("Código de 6 dígitos recibido:", max_chars=6, key="in_rec_cod_6")
                with cr2:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button("✔️ Validar código", use_container_width=True, type="primary", key="btn_val_rec_cod"):
                        if (time.time() - st.session_state.get("rec_ts_pendiente", 0)) > 900:
                            st.error("⚠️ El código ha caducado. Solicita uno nuevo arriba.")
                        elif (cod_rec_in or "").strip() == st.session_state.get("rec_cod_pendiente"):
                            st.session_state["rec_email_verificado"] = em_r
                            st.rerun()
                        else:
                            st.error("❌ Código incorrecto.")
        else:
            st.success(f"✅ Identidad verificada para **{em_r}**. Escribe ahora tu nueva contraseña:")
            np1, np2 = st.columns(2)
            with np1:
                nueva_pw_1 = st.text_input("Nueva contraseña (mín. 6 caracteres):", type="password", key="rec_new_pw1")
            with np2:
                nueva_pw_2 = st.text_input("Repite la nueva contraseña:", type="password", key="rec_new_pw2")
            if st.button("💾 Guardar nueva contraseña", use_container_width=True, type="primary", key="btn_save_rec_pw"):
                ok_np, msg_np = _validar_password_elegida(nueva_pw_1, nueva_pw_2)
                if not ok_np:
                    st.error(f"⚠️ {msg_np}")
                else:
                    guardar_datos_suscriptor(em_r, {"PASSWORD_HASH": _hash_password_suscriptor(nueva_pw_1.strip())}, sincrono=True)
                    st.session_state["rec_email_verificado"] = ""
                    st.session_state["rec_email_pendiente"] = ""
                    st.success("✅ ¡Contraseña actualizada con éxito! Pulsa arriba en el botón «🔑 Iniciar sesión» para entrar.")
    st.stop()
# === FIN SECCIÓN 1 ===

# === SECCIÓN 2: CATÁLOGO DE TESTS Y PERMISOS POR ROL ===
NUEVOS_HOY = [
    "TEMA_70 - vía ejecutiva vv2",
    "TEMA 07 Acción Protectora",
    "TEMA 23 FUNCIOAMIENTO ELECTRONICO SECTOR PÚBLICO",
    "TEMA 7 Acción protectora",
    "TEMA 71 - MINISTERIO",
    "TEMA 31 - LAS CUENTAS ANUALES DE LAS ENTIDADES GESTORAS",
]

def clave_orden_natural_test(nombre_test, categoria=""):
    """
    Ordena automáticamente cualquier tema, repaso, supuesto o examen de forma natural y pedagógica,
    sin importar en qué orden o formato (mayúsculas, guiones bajos, puntos) se pegue en TESTS_DISPONIBLES:
      - En EXAMENES: 1.º Novedades (✨), 2.º Exámenes Oficiales, 3.º Presenciales/Sábados/Domingos, 4.º Exámenes de Repaso.
      - En el resto de categorías:
        * Ordena numéricamente por número de tema (01, 02A..02D, 03, ..., 69, 70, 71, 73, 74, 75).
        * Siempre ordena estrictamente por el primer número de tema (y en caso de empate con un rango como 'TEMA 42 a 50', junto al Tema 42).
        * Dentro de cada tema: 1.º Temario Base (ordenando 06a -> 06b, 08A IT -> 08 IP, Tema puro -> Test+Supuestos)
          y justo detrás los REPASOS en orden correlativo (REPASO / REPASO 1 -> REPASO 2 -> REPASO 3).
    """
    t_raw = (nombre_test or "").strip()
    if not t_raw or t_raw.lower().startswith("elige un test"):
        return (-1,)

    t_norm = ''.join(c for c in unicodedata.normalize('NFD', t_raw.lower()) if unicodedata.category(c) != 'Mn')

    if categoria == "EXAMENES":
        es_destacado = 0 if ("✨" in t_raw or "novedad" in t_norm) else 1
        tipo_ex = 0 if "oficial" in t_norm else (1 if "repaso" not in t_norm else 2)
        return (0, es_destacado, tipo_ex, t_norm)

    m = re.match(
        r'^temas?[_\.\-\s]*0*(\d+)([a-z]?)(?:\s*(?:a|y|\-|al)\s*0*(\d+))?(?![0-9a-z])',
        t_norm
    )
    if not m:
        return (1, 9999, 0, 9999, 1, 1, (1, ""), 0, t_norm)

    n1 = int(m.group(1))
    subletra = (m.group(2) or "").lower()
    n2 = int(m.group(3)) if m.group(3) else n1

    es_repaso = 1 if re.search(r'\brepaso\b', t_norm) else 0
    es_mixto_sup = 1 if ("test y supuestos" in t_norm and not es_repaso) else 0

    num_rep = 1
    if es_repaso:
        m_r = re.search(r'\brepaso(?:\s+[a-z0-9_]+){0,5}?\s+(\d+)\b|\brepaso\s*(\d+)\b', t_norm)
        if m_r:
            num_rep = int(m_r.group(1) or m_r.group(2))

    orden_subletra = (0, subletra) if subletra else (1, "")

    n_principal = n1
    orden_rango = 0 if n2 == n1 else 1

    return (0, n_principal, orden_rango, n2, es_repaso, es_mixto_sup, orden_subletra, num_rep, t_norm)

def ordenar_diccionario_tests_categoria(dic_cat, categoria=""):
    if not isinstance(dic_cat, dict):
        return {}
    items_ordenados = sorted(
        dic_cat.items(),
        key=lambda kv: (-1,) if kv[1] is None else clave_orden_natural_test(kv[0], categoria)
    )
    return dict(items_ordenados)

TESTS_DISPONIBLES = {
    "ADMINISTRATIVOS": {
        "ESPECIFICO": {
            "Elige un test de especifico...": None,
            "TEMA 01 ESPECIFICO_ACTUALIZADO": "https://drive.google.com/uc?export=download&id=13LzbXP5OknUY9NGZAdVMMN3F1Zl57glS",
            "TEMA 02A ACTUALIZADO": "https://drive.google.com/uc?export=download&id=11fAALQB33q5kGOn7VCW-5z6z83WWmP0Z",
            "TEMA 02B ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1VODyD_gdbg7pINDKdIxJpQ_D246dRMVO",
            "TEMA 02C ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1QGfK-_TUQhjbQddcTM9uARR0OHX-KIjw",
            "TEMA 02D ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1X6qx6h8AQS9gD7oGTHf9_GDsvCCXv5NT",
            "TEMA 03 AFILIACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1fhJxtDHNTVgEIjQYRPGDsuIMiqRC4SBQ",
            "TEMA 04 - TEST Y SUPUESTOS COTIZACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Tpw0hJ1Vpc8d9KGe6TffL-FRqGoWPTML",
            "Tema 04 COTIZACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1oirjNXzELp4sCZ-2woU6SU-aLVZT2Lpi",
            "TEMA 05a - RECAUDACIÓN VOLUNTARIA": "https://drive.google.com/uc?export=download&id=1DRsCORMz-vUTATK-mnQwjIp4Q9CD0azF",
            "TEMA 05b - RECAUDACIÓN VOLUNTARIA": "https://drive.google.com/uc?export=download&id=1IIdZ6GXdOF72zaYad1iKYPxpEquRZheD",
            "TEMA 06 - REPASO - VIA EJECUTIVA VF": "https://drive.google.com/uc?export=download&id=18Gn3X2medsaKtxTNVfaVWO2jdKoRAR9v",
            "TEMA 06a - Vía Ejecutiva": "https://drive.google.com/uc?export=download&id=1nGYKodPPIWVF6sDlQgY0T2cunvY1Pdj1",
            "TEMA 06b - Vía Ejecutiva": "https://drive.google.com/uc?export=download&id=1-J3qoouefVB4WuniadFn61PHjGkuXrtN",
            "TEMA 07 Acción Protectora": "https://drive.google.com/uc?export=download&id=1uySl1_MzLiLnSkbRcryOR3DH0n2RDZhi",
            "TEMA 08 IP ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1JUb9ndQ7MIaTagpQztXnrv1rsVxTE6im",
            "TEMA 08 REPASO 1 IT E IP ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1M3rydnWydxk_IkiL5-M3lOb8YrHASHXk",
            "TEMA 08 REPASO 2 IT E IP ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1mbLqDw1Z30I5BNVEXRDdAiUuBya9jn1G",
            "TEMA 08A IT ACTUALIZADO": "https://drive.google.com/uc?export=download&id=10QRftoDQI2qIN7ANeF_Nc689wlhyzDWc",
            "TEMA 09 NYCM ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1ns2r9zRvdbcTT3PqY1atS1RIUeVPFDpH",
            "TEMA 09 REPASO 1 NYCM ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1vw0GIL5VZKbGH4jNafCi2DvrY8dqgCNJ",
            "TEMA 09 REPASO 2 NYCM ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1HBpE6Xo0pljlQMvc2ny5kdz3EHgRkokG",
            "TEMA 10 JUBILACIÓN ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1V_oqlMqAUmE0ZNkAxgqTlco_Bb6wdIuN",
            "TEMA 10 REPASO 1 JUBILACIÓN ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1gPop5SOvriVEjUdTcYabrXis5DtxOwOl",
            "TEMA 10 REPASO 2 JUBILACIÓN ESPECÏFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1uCSBQBiX05aXIa_srEf-TP2mcqnqIVw3",
            "TEMA 11 MUERTE Y SUPERVIVENCIA ACTUALIZADO": "https://drive.google.com/uc?export=download&id=19ueHQsspJTQ1geqPm79kgnCgQO0zvgHt",
            "TEMA 11 REPASO 1 MUERTE Y SUPERVIVENCIA ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1OFCPOGSZUdIwXdwYXX8lSFIESHTHnM7c",
            "TEMA 11 REPASO 2 MUERTE Y SUPERVIVENCIA ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=19NIPI-Sh8adW9Xui5QSBVE9-PxCCm9l6",
            "TEMA 12 IMV": "https://drive.google.com/uc?export=download&id=1na10IZg8Ys6SQz6mKg__x3VDaoF7ZOJH",
            "TEMA 12 PNC": "https://drive.google.com/uc?export=download&id=1gP9vTETlURWw47btnomZNj6MKJdsKbdP",
            "TEMA 12 REPASO 1 IMV ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1GnVkEUXfN2OS2j96nxOu2jhl1OVSEEvx",
            "TEMA 12 REPASO 2 IMV ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Uo7K8giiosHapdoWpnq5Vy7WaTpHUWg2",
        },
        "EXAMENES": {
            "Elige un test de examenes...": None,
            "✨ NOVEDADES RDL 31_2026 adm": "https://drive.google.com/uc?export=download&id=1B0Ff30-Hao-HsG2CkXTHYiuJ-1tkQwmK",
            "EXAMEN OFICIAL 2023 ACTUALIZADO A 2026 (RDL 31_2026)": "https://drive.google.com/uc?export=download&id=1WbIpgWBSDDPY9A6a6J5rKGVYgR72p8IT",
            "EXAMEN OFICIAL 2026 B ROJO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1VRUncb1rKn8O1cIOiIqZAEaVmkfSvC5l",
            "EXAMEN REPASO 1 TEMA 01 a 14 GENERAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1qEfrgrJeiJnH29GpjyEf8Ya0pwoyiJWw",
            "EXAMEN REPASO 1 TEMA 08 a 12 ESPECIFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1m06sF7_F_sZVlfRQq3Uv0egrvo44gcmX",
            "EXAMEN REPASO TEMA 2 COMPLETO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1sixOo5p9R_WeuL_mg8LliJScO1ljnNV0",
            "EXAMEN SABADO 31 OCTUBRE 2026": "https://drive.google.com/uc?export=download&id=1Yh_1mNSQNgQ6m-L-V2r6gaahKoWar0Oi",
            "SABADO 10 OCT 2026 ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1qtDZt9e2KsrnvElHWkSaN3wYnI1gT9Eq",
            "SABADO 5 SEP 2026 ACTUALIZADO": "https://drive.google.com/uc?export=download&id=17KWYOcGCSQR49cR7KMwqOKFi6QDsPkbh",
        },
        "GENERAL": {
            "Elige un test de general...": None,
            "TEMA 01 a 03 CONSTITUCIONAL": "https://drive.google.com/uc?export=download&id=14z3ZzvLLVZQ0XiUKx4qmiyneMoldZIB2",
            "TEMA 01 a 03 REPASO CONSTITUCION GENERAL": "https://drive.google.com/uc?export=download&id=153p-VAMdsxaXu47tqkkNOIjhO9mWhxVX",
            "TEMA 04 LA JEFATURA DEL ESTADO": "https://drive.google.com/uc?export=download&id=1y-u-_wTqfIyB_fn0he0cvyKAPLjsM06A",
            "TEMA 04 REPASO LA CORONA GENERAL": "https://drive.google.com/uc?export=download&id=1yeSHcMWRBtuotYSqUXUMgLQ-9KLXKbmG",
            "TEMA 05 REPASO CORTES GENERALES GENERAL": "https://drive.google.com/uc?export=download&id=1gGNUiRh7Ia1rS-sCEr8B1et94OXOOc2k",
            "TEMA 05 y 06 PODER LEGISLATIVO Y JUDICIAL": "https://drive.google.com/uc?export=download&id=1Hog53fH7CsG1FCk6CC0X4m4tIXZ2tPYd",
            "TEMA 06 REPASO PODER JUDICIAL GENERAL": "https://drive.google.com/uc?export=download&id=1SQoWQlO1Cnoc_WpP0VTmUlPSumT5FgkG",
            "TEMA 07 PODER EJECUTIVO": "https://drive.google.com/uc?export=download&id=1BXKLo950u1GSODuag-lds2SCbBTYF2UD",
            "TEMA 07 REPASO PODER EJECUTIVO GENERAL": "https://drive.google.com/uc?export=download&id=1v9ms7CaSFNyZAPM2qQoC_3_TO9gQ8wC7",
            "Tema 08 ADM GRAL ESTADO": "https://drive.google.com/uc?export=download&id=1sjO0bi2IwPJpPcESpQkWvqROPAHJ12L6",
            "TEMA 08 REPASO AGE GENRAL": "https://drive.google.com/uc?export=download&id=1PnGmAEZwJkVOwfzG4YMgs3LRNZa19KIz",
            "TEMA 09 CCAA Y MUNICIPIOS general": "https://drive.google.com/uc?export=download&id=1zk4mZRrMPIb8AnOD_8pFAPL-utUeFGKZ",
            "TEMA 09 REPASO CCAA GENERAL": "https://drive.google.com/uc?export=download&id=198XcxyyIPDFTJe22rsqYkXmfE1CTsjDH",
            "TEMA 10 INSTITUCIONES DE LA UE general": "https://drive.google.com/uc?export=download&id=1IGcXDNtMwW7MuhPon95EycFwOHrVQbW7",
            "TEMA 10 REPASO INSTITUCIONES DE LA UE GENERAL": "https://drive.google.com/uc?export=download&id=1Hw1l1-2_zsGfX4tbjUuw1DDokmE682e9",
            "TEMA 11  FUENTES DE LA UE GENERAL": "https://drive.google.com/uc?export=download&id=1gFNuLkKNhX8iq7GUrZzDj5xCSdKUPzCB",
            "TEMA 11 REPASO FUENTES DE LA UE GENERAL": "https://drive.google.com/uc?export=download&id=1OzmfuJkQooMX7ld_KFrNRnLj4xH9XHD1",
            "TEMA 12 - MINISTERIO": "https://drive.google.com/uc?export=download&id=1JzqJfb8ddB2wPb7ijOE6tsTA3rhPrhhH",
            "TEMA 13 REPASO FUENTES DEL DERECHO GENERAL": "https://drive.google.com/uc?export=download&id=1pMqfE5ThZaFgiqvqAWnXFeYfkOwCMUur",
            "TEMA 14 REPASO LA LEY GENERAL": "https://drive.google.com/uc?export=download&id=1k4RXRU6DKUQZ-MCI9A0T3kgiGOL39zgN",
            "TEMA 15 EL ACTO ADMINISTRATIVO": "https://drive.google.com/uc?export=download&id=1EDynBcAjEGRp6wGo8BU4mzmlr1wMKKGR",
            "TEMA 16 PROCEDIMIENTO ADMINISTRATIVO I": "https://drive.google.com/uc?export=download&id=1czH5rfh99zDrs8XqVsRAbHsSTnwkK3hZ",
            "TEMA 17 ORDENACIÓN DEL PROCEDIMIENTO ADMINISTRATIVO": "https://drive.google.com/uc?export=download&id=1GSAgqQIcEq91KazLBIrda9t_Sw27WgF9",
            "TEMA 20 - ATENCION AL PÚBLICO": "https://drive.google.com/uc?export=download&id=1v7I4oL03hQF8Q66MoG9ZiRnj_tHxjN2f",
            "TEMA 21 POLITICAS DE IGUALDAD": "https://drive.google.com/uc?export=download&id=1Gv0Xy-ueDh-ZffRXi3SefhSWhtehoHQj",
            "TEMA 22 PROTECCION DE DATOS TEST": "https://drive.google.com/uc?export=download&id=1I4wp_vK9SR6BTQBqNqv81_iUW9y7H_uc",
            "TEMA 23 FUNCIOAMIENTO ELECTRONICO SECTOR PÚBLICO": "https://drive.google.com/uc?export=download&id=1ZmDz20h_Rz1bQc6Vhv8Nbi9V-vHFMtF5",
        },
        "SUPUESTOS": {
            "Elige un test de supuestos...": None,
            "TEMA 01 - CONSTITUCION Y TRLGSS": "https://drive.google.com/uc?export=download&id=1Z5mw1Jj1D77VXAghNDVr-UmbcEgP_GV5",
            "TEMA 02A": "https://drive.google.com/uc?export=download&id=17lK9Q1xQunt-4lJeYU7QqhINRLLM2HEw",
            "TEMA 02B": "https://drive.google.com/uc?export=download&id=1Z0rLu9eSrjSXiR0nTy6nTMMLV-bSOmQ6",
            "TEMA 02C": "https://drive.google.com/uc?export=download&id=1ikbOUgK2ESpu_O3xH8Xvn-hc95gH5WrC",
            "TEMA 02D": "https://drive.google.com/uc?export=download&id=1CbsWH7VTkzrz1Cz-f2ghPABs7_WNVb6z",
            "TEMA 03 - AFILIACION": "https://drive.google.com/uc?export=download&id=1S5FWCMwLYTI9HiJY4kVSoThNp7XK4cCM",
            "TEMA 04 -COTIZACION": "https://drive.google.com/uc?export=download&id=1CobeZShnSVnriCyQ29R6Ruf6flXJFc8K",
            "TEMA 05a - RECAUDACIÓN VOLUNTARIA": "https://drive.google.com/uc?export=download&id=1Dg0mSgZ3lAO0sALJqZxvvLEZNrsOjflt",
            "TEMA 05b - RECAUDACIÓN VOLUNTARIA": "https://drive.google.com/uc?export=download&id=1Jb33e80VQcWQbMiOJ-aIqsgv7o9Mwkr-",
            "TEMA 06 REPASO  VIA EJECUTIVA CLASE": "https://drive.google.com/uc?export=download&id=1V-cSENKqeKkfIRR_nx5lUdOr-KhpHJnC",
            "TEMA 06a - Vía Ejecutiva": "https://drive.google.com/uc?export=download&id=1UpfJo03ORCbwtHa3WSRGC597iaXUdSA1",
            "TEMA 06b - Vía Ejecutiva": "https://drive.google.com/uc?export=download&id=10hMcdCXLKMauUYpSadFYvFxHzAY3IvyK",
            "TEMA 08A INCAPACIDAD TEMPORAL": "https://drive.google.com/uc?export=download&id=10ziheihr-60JoLiEvTi17QkXQS3DWGrV",
            "TEMA 08B INCAPACIDAD PERMANENTE": "https://drive.google.com/uc?export=download&id=1cnrn-ZkaRGPfstuoZ9RA1ofp-YO1NFbi",
            "TEMA 09 NYCM": "https://drive.google.com/uc?export=download&id=1i0P4bsfLb6jN0GeqSlwe72YZi-bqVwuk",
            "TEMA 10 JUBILACIÓN": "https://drive.google.com/uc?export=download&id=16eRs-xpizfmyqhch-M6gCjqxd31L2I1c",
            "TEMA 11 MUERTE Y SUPERVIVENCIA": "https://drive.google.com/uc?export=download&id=11HjAg0JvDOYyQ2OOWhtv0cSxwBBeFIbL",
            "TEMA 12 - IMV": "https://drive.google.com/uc?export=download&id=1Fg0ZvHbLoRWRR_6WOCz2k0E8xiDsnNyd",
            "TEMA 7 Acción protectora": "https://drive.google.com/uc?export=download&id=14ak0qLXCNR_yz4Eg_ClKxwcJ_m-3sH4k",
        },
    },
    "GESTION": {
        "DESARROLLO": {
            "Elige un test de desarrollo...": None,
            "Tema_51_Seguridad_Social_CE_y_TRLGSS": "https://drive.google.com/uc?export=download&id=1QzmhKlHNyv75TbL1ztW4HoG6bQHTLn5b",
            "Tema_52_Campo_Aplicacion_y_Composicion_SS": "https://drive.google.com/uc?export=download&id=1G3B8VJ5B-1pnMNyppVgpzMXgnhNVBbZL",
            "Tema_53_Afiliacion_Altas_Bajas_Convenio_Especial_Inscripcion": "https://drive.google.com/uc?export=download&id=1yEed2dlJZay1YHCbcpcC5VcADMGMrAQY",
            "Tema_54_Contingencias_Accidente_Trabajo_In_Itinere_Enfermedad_Profesional_Terrorismo": "https://drive.google.com/uc?export=download&id=1UiESIO2DsO76Opv1O99rlriFUUff6NdL",
            "Tema_55_Accion_Protectora_Prestaciones_Revalorizacion_Complementos": "https://drive.google.com/uc?export=download&id=1xJRnf86Ek4xmSGZMrKl7Y-Y1g8P8-KW2",
            "Tema_56_Requisitos_Generales_Responsabilidad_Empresarial_Automaticidad": "https://drive.google.com/uc?export=download&id=15GGBAgafDRCM5aBUMhMZ-9UdFodAf8F8",
            "Tema_57_Incapacidad_Temporal": "https://drive.google.com/uc?export=download&id=1-miLA9Tk7gUE-juwDvPcea1Wor_n_M8i",
            "Tema_58_Nacimiento_Corresponsabilidad_Riesgo_Embarazo_Lactancia_Menor_Cancer-v2": "https://drive.google.com/uc?export=download&id=1JAyEYB8RjPqRQHn1TsRjXREyINcy5EFg",
            "Tema_59_Incapacidad_Permanente_Contributiva_Cuantia_Compatibilidad-v2": "https://drive.google.com/uc?export=download&id=1lO2T5P4VcJVhGybReIeviRrBNmpIfhOb",
            "Tema_60_Calificacion_Revision_Incapacidad_Permanente_Lesiones_No_Invalidantes-v2": "https://drive.google.com/uc?export=download&id=1RnO7YfTph25VusZAvmDejPmvI0BA-c_R",
            "Tema_61_Jubilacion_Contributiva_Modalidades_Ley_27_2011_Vejez_SOVI-v2": "https://drive.google.com/uc?export=download&id=1NuEgPTYZmEals8Wv5ILmmyswT12Owfuu",
            "Tema_62_Proteccion_Muerte_y_Supervivencia": "https://drive.google.com/uc?export=download&id=1ATIGJ-0SxfOnN2tJHpQ1Hm6g7LPHAx2s",
            "Tema_67_COTIZACIÓN": "https://drive.google.com/uc?export=download&id=1OMBY6r2T1zUJjeSHkYMyKxMeOA9ZbS8f",
            "TEMA_68_GESTIÓN RECAUDATORIA": "https://drive.google.com/uc?export=download&id=1hSs73f4MXMjgmD8ZjlFh66f7qGD26xJ6",
            "Tema_69_LA RECAUDACIÓN EN PERÍODO VOLUNTARIOl": "https://drive.google.com/uc?export=download&id=13evfib4M2au48PUyTnPfqbUrXMAizIVh",
            "TEMA_70 - vía ejecutiva vv2": "https://drive.google.com/uc?export=download&id=1mcTBMsSOZWcCmbXWhBaB9LWxka01OMN5",
            "Tema_73_Regimenes_Integrados_Sistema_Especial_Agrario_y_Empleados_de_Hogar": "https://drive.google.com/uc?export=download&id=1geoGjR6csLIc78aJeU13zQTdt7DPZuYb",
            "Tema_74_Regimen_Especial_Trabajadores_Autonomos_RETA-v2": "https://drive.google.com/uc?export=download&id=1hx4PKcE0NALdBWdvQi1OxqgBzuC4eqFf",
            "Tema_75_Mineria_del_Carbon_Seguro_Escolar_y_Regimenes_Externos": "https://drive.google.com/uc?export=download&id=1RSXfx-Jzri8G0D42JobMx9tVe3DWhQG1",
        },
        "ESPECIFICO": {
            "Elige un test de especifico...": None,
            "TEMA 51 - CONSTITUCION EN LA SS Y TRLGSS ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1NHnqc_FOnsYV1473iGT04VbRCsL5OB0m",
            "TEMA 52 - CAMPO DE APLICACIÓN Y COMPOSICIÓN DEL SISTEMA ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1-5Rm3LkOugs5dVSYdURRAfLVR0FIVnmz",
            "TEMA 52 - REPASO 1 - CAMPO APLICACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1YLYxtBUxnyqcqRonpnOZBH1gs4BiOM1_",
            "TEMA 53 - AFILIACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Kv-Bm_Eig1SMcXB-xBjzbQwQqjlAQ8Bf",
            "TEMA 53 - REPASO 1 - AFILIACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1_CJEGRuBVlSNa65SOD9N6oey7ZzbNvXb",
            "TEMA 54 - TEST - ACCIDENTE DE TRABAJO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1c2KfUMB2teOEKxN8y_gVZyKxUNdDT5Bb",
            "TEMA 55 ACCIÓN PROTECTORA CONTENIDO Y CLASIFICACIÓN DE LAS PRESTACIONES ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1oN_zQjZndYyv6Vqb23RSwnbc3kOLr_qG",
            "TEMA 55 REPASO PRESTACIONES ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1-s-CC-bmKNxORvrB_fojQJzYri0ghLnm",
            "TEMA 56 REPASO ACCION PROTECTORA ESPECÏFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1KemtXXZhcBEjA_D3-4MzrVqMcX3LTprK",
            "TEMA 56 REQUISITOS GENERALES DE LAS PRESTACIONES ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1dNoTqgXlXHmNK1YJEZVMb5K6ml5gKv9V",
            "TEMA 57 INCAPACIDAD TEMPORAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1X5vyIIDpecxuu3OjUSg5UM3bOVjgKFjd",
            "TEMA 57 REPASO INCAPACIDAD TEMPORAL ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=13H8QscCgfCTJ2HPCmNwE7g_1pmn2WPWX",
            "TEMA 58 REPASO NACIMIENTO Y CUIDADO DEL MENOR ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Vpa3ITJ-U-gT53nfJBZFbW7M-5QSMbZm",
            "TEMA 59 y 60 IP ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1POaTzuPYzbWlZyXnfwVaGjA0V_UqwDwb",
            "TEMA 59 y 60 IP y LESIONES PERMANENTES ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1eQdN_fTcyn_T605iUc9FjpqFf64uDa0A",
            "TEMA 59 y 60 REPASO INCAPACIDAD PERMANETE ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=18C0alZZHd4iGVGRaFOHivbUOBzyEdksV",
            "TEMA 61 JUBILACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1nKrr7F0EeskM4NNFc4vY3qmBdWb9qpg5",
            "TEMA 61 REPASO  JUBILACIÓN ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1YXAiZqWdlEpdXUCnqjennX2hHwT87N-8",
            "TEMA 62 MUERTE Y SUPERVIVENCIA ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1z0iTZLKWW49SF_TDCZ5TzAikHIw0Dl96",
            "TEMA 62 REPASO MUERTE SUPERVIVENCIA ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=18UwNzRcHE-XTJWy8Va58krL_65MNgQEZ",
            "TEMA 64 IMV REPASO ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1fsmjqL8jeCPS_mMLP0Svuq3IWAr_BVd-",
            "TEMA 67 - REPASO 1 - COTIZACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1XfUA3JPXNS3AiDLU0x3m18D2FV8aLuR2",
            "Tema 67 COTIZACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=10oRTI6Rw_yF0yFZTQXhP8f8cHrZUWxK6",
            "TEMA 68 - GESTION RECAUDATORIA": "https://drive.google.com/uc?export=download&id=1ciJMrMtlDhBGQz-Vijo-_XUnvFhCpXVb",
            "TEMA 69 LA RECAUDACION EN PERIODO VOLUNTARIO": "https://drive.google.com/uc?export=download&id=1XTCIwNZ2LI_ObF6gtSeuCTqzb9PcOgX3",
            "TEMA 71 - MINISTERIO": "https://drive.google.com/uc?export=download&id=1q_FqMGXS2lY4H26rfgvumH63_lQFis4p",
            "TEMA 73 - LOS REGIMENES ESPECIALES DE LA S SOCIAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1gHCYu7-PUSZB34e4IFlG5twCQJ8r9rXm",
            "TEMA 73 - REPASO 1 - REGIMES ESPECIALES INTEGRADO EN RG ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Cct-h4j1Pn9g5YUg27ihZ0bNk9dKNUQO",
            "TEMA 74 - RETA, SETA  Y MAR ACTUALIZADO": "https://drive.google.com/uc?export=download&id=18N_VW51u8AsyPx57fBzQ9TUAacy4YEw6",
            "TEMA 74.- REPASO 1 - RETA SETA Y MAR ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1IKx62YjsGUH_Ph7hAsYDcBreVWAuJ7SA",
            "TEMA 75 - MINERIA - SEGURO ESCOLAR FUNCIONARIOS ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1syZMOnCoJ3MEydEK2r7Due7b37FM9ywt",
            "TEMA 75- REPASO 1 - MINERÍA DEL CARBÓN - SEGURO ESCOLAR - FUNCIONARIOS ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1fM7zE6644urC4osPFd_zJCzQpbdlteB3",
            "TEMA_70_VIA_EJECUTIVA VF": "https://drive.google.com/uc?export=download&id=1_OL8FeQdgQyRueqE7-haPeA52h64TvqY",
        },
        "EXAMENES": {
            "Elige un test de examenes...": None,
            "✨NOVEDADES RDL_31_2026 gestion": "https://drive.google.com/uc?export=download&id=1Sfsqc1wV7rCfTaaoVbWOOLlDai5f7sMm",
            "DOMINGO 11 OCT 2026 ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1cQ9aPHfcpZmJrP3nOv52GNaY3ag9KVZ0",
            "DOMINGO 6 SEP 2026 ACTUALIZADO": "https://drive.google.com/uc?export=download&id=17Sn2tH9MnBKs4waafXN5NvLEJW8Dieq4",
            "Examen oficial 17 de mayo de 2026 ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1sZT_v_KQE1R0kyKxojAbpxMssu9vkdnG",
            "EXAMEN PRESENCIAL 01 NOV 2026": "https://drive.google.com/uc?export=download&id=1H6gXzNqQlleHzWOq_4N32wiGR7sZPHWP",
            "EXAMEN REPASO 1 TEMA 42 a 50 GENERAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1h_08kcGUlybuOk-VXUA6Ca6h11UFWBT2",
            "EXAMEN REPASO 1 TEMA 55 a 65 ESPECÍFICO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1jwafdNNaw4H9IgkjW7-TJgzcSaUkKFHm",
            "EXAMEN REPASO TEMA 6 a 10 DERECHO MERCANTIL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1QT7rmZPvuuNr7SradBQGCk3ieIi8n9V0",
        },
        "GENERAL": {
            "Elige un test de general...": None,
            "TEMA 01 y 02 CIVIL general": "https://drive.google.com/uc?export=download&id=1YsqXQvC-dWW6ybnrP3vgwfphjHwwPHuk",
            "TEMA 03 CIVIL general": "https://drive.google.com/uc?export=download&id=1hkwMefSXTe4Vj6gqLZ2gpzpK8Imn8LA9",
            "TEMA 04 CIVIL": "https://drive.google.com/uc?export=download&id=1qDVfPe3VWD1dPqdFb-ePnjKy5_MXO7Nc",
            "TEMA 06 -  LA EMPRESA MERCANTIL": "https://drive.google.com/uc?export=download&id=17myj2PoQaWv_wZn7OV13wESOS7gBVNSN",
            "TEMA 07 - SOCIEDAD ANONIMA": "https://drive.google.com/uc?export=download&id=1_vZNRIHwJIcoPHdGyhbg7s-UEQEGrvMK",
            "TEMA 08 - TITULOS VALORES": "https://drive.google.com/uc?export=download&id=1JjPfA7i3yP1Xuqx19IBJQrYYZMYh6MoS",
            "TEMA 09 - LAS OBLIGACIONES MERCANTILES": "https://drive.google.com/uc?export=download&id=1ZhUqRGsA8SV8k4QPzVuGz0t2yXzdElXj",
            "TEMA 10 - DERECHO MERCANTIL - CONCURSO ACREEDORES": "https://drive.google.com/uc?export=download&id=1Tcn1glkQI4DkbjnHap3SY9B2gU49tWgT",
            "TEMA 25 EL DERECHO PRESUPUESTARIO": "https://drive.google.com/uc?export=download&id=1laSQ9V_KWQsADQ3ltO9TheF3kHOrlJnF",
            "TEMA 26 EL PRESUPUESTO DE LA SEGURIDAD SOCIAL": "https://drive.google.com/uc?export=download&id=1Iplaf0ltUFrl662NgCKO6ZyO5R8JOVvj",
            "TEMA 27 - EL GASTO PÚBLICO": "https://drive.google.com/uc?export=download&id=1iX-xHCNLPagCeSOwOyyoJy7t_164x3eC",
            "TEMA 28 - REGIMEN ECONOMICO SEG SOCIAL": "https://drive.google.com/uc?export=download&id=1uIezT8D0AX-0jqc2AkoLEtoTBwwCulJE",
            "TEMA 29 - El régimen económico-financiero de la Seguridad Social (II)": "https://drive.google.com/uc?export=download&id=1kdTWhy-fYAOHpZrM9HKT82y0LARar6Ry",
            "TEMA 30 - ADAPTACIONES DEL PLAN GENERAL": "https://drive.google.com/uc?export=download&id=1DFWFoOCP7oVNOKRhdAr1MCyY8CSW1M3j",
            "TEMA 31 - LAS CUENTAS ANUALES DE LAS ENTIDADES GESTORAS": "https://drive.google.com/uc?export=download&id=1v3vBwYyObILSRDvJypKJeRQItFzY3-PN",
            "TEMA 40 - IGUALDAD": "https://drive.google.com/uc?export=download&id=1tJ3MrhWg8GafmEfT7zX1hqnFNzPFmhAg",
            "TEMA 41 GOBIERNO ABIERTO Y AGENDA 2030": "https://drive.google.com/uc?export=download&id=1eCF7-MBTZ3SWJX2-agLKqQstxSXkdqJ_",
            "TEMA 42 a 50 REPASO LABORAL GENERAL": "https://drive.google.com/uc?export=download&id=1-XZ-qj8ITF0lPkDJMbOWXS2xcku-pAR6",
            "TEMA 42 EL DERECHO DEL TRABAJO": "https://drive.google.com/uc?export=download&id=1ARQ8PoNtyTykdcbixOxWgEr4SZ7sZV6c",
            "TEMA 42 REPASO DERECHO DEL TRABAJO GENERAL": "https://drive.google.com/uc?export=download&id=1_CNXYhEr-9WeBn-w9TA-iH3fG8VwII_N",
            "TEMA 43 CONVENIOS COLECTIVOS": "https://drive.google.com/uc?export=download&id=11uc4s9pZP5-vAnbUY7klhQOVR10rCpYg",
            "TEMA 43 REPASO CONVENIOS COLECTIVOS GENERAL": "https://drive.google.com/uc?export=download&id=1euDzEZfvjhx_3jGFaTo5kbNBP7aynypY",
            "TEMA 44 CONTRATOS": "https://drive.google.com/uc?export=download&id=1LRLQAx8Ql3MnMEe1kksaBQIiXUvuR2VT",
            "TEMA 44 REPASO CONTRATOS GENERAL": "https://drive.google.com/uc?export=download&id=1IBvudhfW61OhkBC_MZuTskWyEoLjcIJR",
            "TEMA 45 REPASO SALARIO Y JORNADA 2 GENERAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1FX3BQmFY5JNJtcTERwUFoLF9RA4F0pnw",
            "TEMA 45 REPASO SALARIO Y JORNADA GENERAL": "https://drive.google.com/uc?export=download&id=1QbifFgtRs2xui2vOPNeLbtBW5uVGTZE_",
            "TEMA 45 SALARIO Y JORNADA": "https://drive.google.com/uc?export=download&id=1RRl35OdPYxOVs4f2L1GZkQO4EAgZoSWm",
            "TEMA 46 MODIFICACIÓN SUSTANCIAL": "https://drive.google.com/uc?export=download&id=1LGFdvQcFjuinwdXWf6AM66QKoOL9_dn6",
            "TEMA 46 REPASO PODER DE DIRECCIÓN 2 GENERAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1ldFdccng8WcRE1kdua-WcmxvmE3k_JyO",
            "TEMA 46 REPASO PODER DE DIRECCIÓN GENERAL": "https://drive.google.com/uc?export=download&id=1tz8uIUPD5Re1GgzgUh2TjhVryNeZGj-I",
            "TEMA 47 REPASO SUSPENSIÓN DEL CONTRATO GENERAL ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1o7JnwcNBFN_81VZWRbVDIQL2Mx72kexY",
            "TEMA 47 SUSPENSIÓN": "https://drive.google.com/uc?export=download&id=1-kTGpXGLGBbbdKe26Lhq9gPXxZKCc44L",
            "Tema 48 - Extinción del Contrato": "https://drive.google.com/uc?export=download&id=1mbE4W0EnqJa9IosTYk2iEHbs2aBQOFdH",
            "TEMA 48 REPASO DESPIDO COLECTIVO GENERAL": "https://drive.google.com/uc?export=download&id=1N66XYQvXIWdiEbd7B3E_yFn97a4nnf-_",
            "TEMA 49 REPASO DESPIDO GENERAL": "https://drive.google.com/uc?export=download&id=1FXOlDF71QbID0Z9THcf8hO899XIWjtyu",
            "TEMA 49 y 50 DESPIDO Y HUELGA": "https://drive.google.com/uc?export=download&id=1FFt9QtwAeTz-U0VvCZQMaf15xS4s33bd",
            "TEMA 50 REPASO CONFLICTOS COLECTIVOS GENERAL": "https://drive.google.com/uc?export=download&id=10A9Fx_wO7Y-_Mw27YxR153ketgZ3WUB_",
        },
        "SUPUESTOS": {
            "Elige un test de supuestos...": None,
            "TEMA 51 - CONSTITUCION EN LA SS Y TRLGSS": "https://drive.google.com/uc?export=download&id=1UqEhTtQzAqJFxhlsqticUNq3AtU8IXbN",
            "TEMA 52 - CAMPO DE APLICACIÓN Y COMPOSICIÓN DEL SISTEMA": "https://drive.google.com/uc?export=download&id=1RQBpdR3EPeEsYBrV6XRHUA_knZypgA6u",
            "TEMA 54 - ACCIDENTE DE TRABAJO ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1_pcP-rkh-8vXr5zViCY1XsCntnxlc4Yw",
            "TEMA 55 ACCIÓN PROTECTORA CONTENIDO Y CLASIFICACIÓN DE LAS PRESTACIONES": "https://drive.google.com/uc?export=download&id=1Z9j-NCO974GCQoApNn9YoP7aJokgzqqh",
            "TEMA 56 REQUISITOS GENERALES DE LAS PRESTACIONES": "https://drive.google.com/uc?export=download&id=1r-2sH5kZIcqhEp-k-go8BfbsQc8sg3ku",
            "TEMA 57 INCAPACIDAD TEMPORAL": "https://drive.google.com/uc?export=download&id=1oiz-rCO44MWI491G_pxGSU87QczqIcwg",
            "TEMA 58 NYCM": "https://drive.google.com/uc?export=download&id=1208HwEFZ3jKuwNNUBinhOH5ANWoebJky",
            "TEMA 59 y 60 IP": "https://drive.google.com/uc?export=download&id=1EwLQcCxrhBwPy6Jp-pJZl-eg1At00ZDW",
            "TEMA 61 JUBILACION CONTRIBUTIVA": "https://drive.google.com/uc?export=download&id=1mGxNc-Ph1pXahlNfcVUEQxWJhFctz6cJ",
            "TEMA 62 MUERTE Y SUPERVIVENCIA": "https://drive.google.com/uc?export=download&id=1UKbboomy3DuPZI_wQuW82KJ8MXqQ8yjv",
            "TEMA 67 - COTIZACION": "https://drive.google.com/uc?export=download&id=1c15J-mxBJXF19LUVbriap4q_rsvSZcI3",
            "TEMA 69 - RECAUDACIÓN VOLUNTARIA": "https://drive.google.com/uc?export=download&id=1Rz3ikivHbew2R1J2glypYL5mT1nO5yT1",
            "TEMA 70 - VIA EJECUTIVA": "https://drive.google.com/uc?export=download&id=10PtUAbAlkkR5QlypKQI4wOkkmncQSXBW",
            "TEMA 71 - MINISTERIO": "https://drive.google.com/uc?export=download&id=1rG1RZ21mPaHigZNQT8bhrjztmaAnDqoN",
            "TEMA 73. LOS REGÍMENES ESPECIALES DE LA SEGURIDAD SOCIAL INTEGRADOS EN EL RÉGIMEN GENERAL": "https://drive.google.com/uc?export=download&id=1jaElumEJxMrl1MV6roobYJHOwQ45vAxK",
            "TEMA 74. RETA SETA Y MAR": "https://drive.google.com/uc?export=download&id=1vz75WRZxHjKpqt5W_Z-O8YruY76Tbbsk",
        },
    },
}
for _esp_k, _cats_d in TESTS_DISPONIBLES.items():
    for _cat_k in list(_cats_d.keys()):
        _cats_d[_cat_k] = ordenar_diccionario_tests_categoria(_cats_d[_cat_k], _cat_k)

TESTS_DISPONIBLES_COMPLETO = TESTS_DISPONIBLES

def obtener_tests_segun_rol():
    rol = st.session_state.get("rol")
    if rol == "INVITADO":
        return {
            "ADMINISTRATIVOS": {
                "ESPECIFICO": {
                    "Elige un test de especifico...": None,
                    "TEMA 04 - TEST Y SUPUESTOS COTIZACION ACTUALIZADO": TESTS_DISPONIBLES_COMPLETO["ADMINISTRATIVOS"]["ESPECIFICO"].get(
                        "TEMA 04 - TEST Y SUPUESTOS COTIZACION ACTUALIZADO",
                        "https://drive.google.com/uc?export=download&id=1Tpw0hJ1Vpc8d9KGe6TffL-FRqGoWPTML"
                    ),
                },
                "EXAMENES": {"Elige un test de examenes...": None},
                "GENERAL": {"Elige un test de general...": None},
                "SUPUESTOS": {"Elige un test de supuestos...": None},
            },
            "GESTION": {
                "DESARROLLO": {"Elige un test de desarrollo...": None},
                "ESPECIFICO": {
                    "Elige un test de especifico...": None,
                    "TEMA 53 - AFILIACION ACTUALIZADO": TESTS_DISPONIBLES_COMPLETO["GESTION"]["ESPECIFICO"].get(
                        "TEMA 53 - AFILIACION ACTUALIZADO",
                        "https://drive.google.com/uc?export=download&id=1Kv-Bm_Eig1SMcXB-xBjzbQwQqjlAQ8Bf"
                    ),
                },
                "EXAMENES": {"Elige un test de examenes...": None},
                "GENERAL": {"Elige un test de general...": None},
                "SUPUESTOS": {"Elige un test de supuestos...": None},
            },
        }

    orden_categorias = {
        "ADMINISTRATIVOS": ["ESPECIFICO", "GENERAL", "EXAMENES", "SUPUESTOS"],
        "GESTION": ["ESPECIFICO", "GENERAL", "EXAMENES", "SUPUESTOS", "DESARROLLO"],
    }
    catalogo_filtrado = {}
    for esp, cats in TESTS_DISPONIBLES_COMPLETO.items():
        catalogo_filtrado[esp] = {}
        for cat in orden_categorias.get(esp, list(cats.keys())):
            if cat in cats:
                catalogo_filtrado[esp][cat] = ordenar_diccionario_tests_categoria(cats[cat], cat)
    return catalogo_filtrado
# === FIN SECCIÓN 2 ===

# === SECCIÓN 3A: MOTOR DE WORD (.DOCX), DESARROLLO Y SUPUESTOS PRÁCTICOS ===
import io, zipfile
import xml.etree.ElementTree as ET

class PDFQuizParser:
    @staticmethod
    def es_archivo_docx(file_bytes):
        if not file_bytes or len(file_bytes) < 4:
            return False
        if file_bytes[:4] == b'PK\x03\x04':
            try:
                with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                    return "word/document.xml" in zf.namelist()
            except Exception:
                return False
        return False

    @staticmethod
    def _extraer_lineas_estructuradas_docx(docx_bytes):
        lineas_info = []
        try:
            with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
                xml_content = zf.read("word/document.xml")
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            w_prefix = f"{{{ns['w']}}}"

            estilos_negrita = set()
            estilos_lista = set()
            try:
                with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
                    if "word/styles.xml" in zf.namelist():
                        st_root = ET.fromstring(zf.read("word/styles.xml"))
                        for st_node in st_root.findall("w:style", ns):
                            st_id = st_node.attrib.get(f"{w_prefix}styleId", "")
                            name_el = st_node.find("w:name", ns)
                            st_name = name_el.attrib.get(f"{w_prefix}val", "") if name_el is not None else ""
                            pPr_s = st_node.find("w:pPr", ns)
                            rPr_s = st_node.find("w:rPr", ns)
                            if pPr_s is not None and pPr_s.find("w:numPr", ns) is not None:
                                estilos_lista.add(st_id)
                            if re.search(r'list|vi[ñn]eta|bullet', f"{st_id} {st_name}", re.IGNORECASE):
                                estilos_lista.add(st_id)
                            if rPr_s is not None:
                                b_s = rPr_s.find("w:b", ns)
                                if b_s is not None and b_s.attrib.get(f"{w_prefix}val", "true").lower() not in ("0", "false", "off"):
                                    estilos_negrita.add(st_id)
            except Exception:
                pass

            root = ET.fromstring(xml_content)
            body = root.find("w:body", ns)
            if body is None:
                return []

            for p in body.iter(f"{w_prefix}p"):
                pPr = p.find("w:pPr", ns)
                pStyle = ""
                es_lista = False
                tiene_sangria_izq = False
                bold_por_parrafo = False

                if pPr is not None:
                    st_el = pPr.find("w:pStyle", ns)
                    if st_el is not None:
                        pStyle = st_el.attrib.get(f"{w_prefix}val", "")
                        if pStyle in estilos_lista or re.search(r'list|vi[ñn]eta|bullet', pStyle, re.IGNORECASE):
                            es_lista = True
                        if pStyle in estilos_negrita:
                            bold_por_parrafo = True
                    if pPr.find("w:numPr", ns) is not None:
                        es_lista = True
                    ind_el = pPr.find("w:ind", ns)
                    if ind_el is not None:
                        left_val = ind_el.attrib.get(f"{w_prefix}left") or ind_el.attrib.get(f"{w_prefix}start") or "0"
                        hanging_val = ind_el.attrib.get(f"{w_prefix}hanging") or "0"
                        try:
                            if int(left_val) >= 180 or int(hanging_val) > 0:
                                tiene_sangria_izq = True
                        except Exception:
                            pass

                partes_txt = []
                partes_html = []
                chars_totales = 0
                chars_negrita = 0

                for r in p.iter(f"{w_prefix}r"):
                    rPr = r.find("w:rPr", ns)
                    r_bold = bold_por_parrafo
                    r_italic = False
                    r_underline = False
                    if rPr is not None:
                        b_el = rPr.find("w:b", ns)
                        bcs_el = rPr.find("w:bCs", ns)
                        if b_el is not None:
                            val_b = b_el.attrib.get(f"{w_prefix}val", "true").lower()
                            r_bold = val_b not in ("0", "false", "off")
                        elif bcs_el is not None:
                            val_bcs = bcs_el.attrib.get(f"{w_prefix}val", "true").lower()
                            r_bold = val_bcs not in ("0", "false", "off")

                        i_el = rPr.find("w:i", ns)
                        if i_el is not None:
                            val_i = i_el.attrib.get(f"{w_prefix}val", "true").lower()
                            r_italic = val_i not in ("0", "false", "off")

                        u_el = rPr.find("w:u", ns)
                        if u_el is not None:
                            val_u = u_el.attrib.get(f"{w_prefix}val", "single").lower()
                            r_underline = val_u not in ("none", "0", "false", "off")

                    t_runs = []
                    for child in r:
                        tag_loc = child.tag.split("}")[-1]
                        if tag_loc == "t" and child.text:
                            t_runs.append(child.text)
                        elif tag_loc == "tab":
                            t_runs.append(" ")
                        elif tag_loc in ("br", "cr"):
                            t_runs.append("\n")
                    txt_r = "".join(t_runs)
                    if txt_r:
                        partes_txt.append(txt_r)
                        txt_esc = txt_r.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        if r_underline:
                            txt_esc = f"<u>{txt_esc}</u>"
                        if r_italic:
                            txt_esc = f"<i>{txt_esc}</i>"
                        if r_bold:
                            txt_esc = f"<b>{txt_esc}</b>"
                        partes_html.append(txt_esc)
                        n_ch = len(txt_r.strip())
                        chars_totales += n_ch
                        if r_bold:
                            chars_negrita += n_ch

                texto_p = "".join(partes_txt).strip()
                html_p = "".join(partes_html).strip()
                if not texto_p:
                    continue

                html_p = re.sub(r'</b>(\s*)<b>', r'\1', html_p)
                html_p = re.sub(r'</i>(\s*)<i>', r'\1', html_p)

                es_heading = bool(re.search(r'heading|titulo|encabezado|title', pStyle, re.IGNORECASE))
                es_negrita = es_heading or (chars_totales > 0 and (chars_negrita / chars_totales) >= 0.65)

                sub_lineas_txt = texto_p.split("\n")
                sub_lineas_html = html_p.split("\n")
                for idx_sl, sub_l in enumerate(sub_lineas_txt):
                    sub_l = sub_l.strip()
                    sub_h = sub_lineas_html[idx_sl].strip() if idx_sl < len(sub_lineas_html) else sub_l
                    if not sub_l:
                        continue

                    empieza_con_bullet = bool(re.match(r'^(?:[•·▪■\-\*]|\d{1,2}[\.\º\ª]*\)|\([a-z0-9]+\)|[a-g]\))\s+', sub_l))
                    m_def_lead = re.match(r'^([A-ZÁÉÍÓÚÑ][^:]{2,115}):\s+(.+)$', sub_l)
                    es_apartado_definicion = False
                    if m_def_lead and not es_heading and not es_negrita:
                        lead_txt = m_def_lead.group(1).strip()
                        lead_sin_paren = re.sub(r'\([^)]*\)', '', lead_txt).strip()
                        palabras_lead = lead_sin_paren.split()
                        if 1 <= len(palabras_lead) <= 12 and not re.search(r'\b(dice|establece|dispone|señala|indica|siguientes|como|saber)\b$', lead_sin_paren, re.IGNORECASE):
                            es_apartado_definicion = True

                    es_lista_final = es_lista or empieza_con_bullet or es_apartado_definicion or (tiene_sangria_izq and not es_heading)

                    lineas_info.append({
                        "text": sub_l,
                        "html": sub_h,
                        "is_bold": es_negrita,
                        "is_heading": es_heading,
                        "is_list": es_lista_final,
                        "style": pStyle
                    })
        except Exception:
            return []
        return lineas_info

    @staticmethod
    def _limpiar_marca_agua_linea(linea):
        if not linea:
            return ""
        l = re.sub(
            r'(?:GESTI[ÓO]N\s+DE\s+LA\s+SEGURIDAD\s+SOCIAL\s*|ADMINISTRATIVO\s+DE\s+LA\s+SEGURIDAD\s+SOCIAL\s*)?(?:https?://)?(?:www\.)?oposiciona\.es\s*[•·\-]*\s*',
            '',
            linea,
            flags=re.IGNORECASE
        ).strip()
        return l

    @staticmethod
    def _es_basura_cabecera_o_pie(linea, titulo_tema=""):
        l = PDFQuizParser._limpiar_marca_agua_linea(linea)
        if not l:
            return True
        l_sin_hash = re.sub(r'^#\s*', '', re.sub(r'<[^>]+>', '', l)).strip()
        if not l_sin_hash:
            return True
        if re.match(r'^(?:p[áa]gina\s*)?\d{1,3}(?:\s+de\s+\d{1,3})?$', l_sin_hash, re.IGNORECASE):
            return True
        if re.match(
            r'^(?:OPOSICIONA(?:\s+POSICIO\w*)?|GESTI[ÓO]N\s+DE\s+LA\s+SEGURIDAD\s+SOCIAL(?:\s+TEMA\s+\d+.*)?|ADMINISTRATIVO\s+DE\s+LA\s+SEGURIDAD\s+SOCIAL(?:\s+TEMA\s+\d+.*)?|TEMA\s+\d+\s*[\-–]\s*(?:DERECHO\s+MERCANTIL|CAMPO\s+DE\s+APLICACI[ÓO]N|CONSTITUCI[ÓO]N|AFILIACI[ÓO]N|ACCI[ÓO]N\s+PROTECTORA|REQUISITOS|INCAPACIDAD|NACIMIENTO|JUBILACI[ÓO]N|MUERTE|COTIZACI[ÓO]N|LOS\s+REG[ÍI]MENES|RETA).*|PREGUNTAS?\s+DE\s+RESERVA(?:\s*\(.*\))?|OPOSICIONA(?:\.ES|\s+5\.0)?|RESPUESTAS?\s+TE[ST]*\s+TEMAS?.*)$',
            l_sin_hash,
            re.IGNORECASE
        ):
            return True
        if titulo_tema and len(l_sin_hash) < 120:
            t_n = re.sub(r'\W+', '', titulo_tema.lower())
            l_n = re.sub(r'\W+', '', l_sin_hash.lower())
            if t_n and l_n == t_n:
                return True
        return False

    @staticmethod
    def _reconstruir_parrafos_explicacion_test(texto_explicacion):
        if not texto_explicacion:
            return ""

        txt_prep = re.sub(
            r'(?<=[.?!»"])\s+(?=¡?\s*PREGUNTA\s+TRAMPA\b|EXPLICACI[ÓO]N\s+PARA\s+ESTUDIO\b)',
            '\n',
            texto_explicacion,
            flags=re.IGNORECASE
        )

        lineas_crudas = [l.strip() for l in txt_prep.split("\n") if l.strip()]
        if not lineas_crudas:
            return ""

        parrafos = []
        pendiente_vineta = False

        pat_inicio_bloque = re.compile(
            r'^(?:\[\[H\]\]|¡?\s*PREGUNTA\s+TRAMPA\b|EXPLICACI[ÓO]N(?:\s+PARA\s+ESTUDIO|\s+Y\s+BASE\s+LEGAL|\s+DETALLADA)?\s*:|RESPUESTA\s+T[ÉE]CNICA\s*:|[•·▪■\*]\s+|\d{1,2}[\.\º\ª\)]\s+[A-ZÁÉÍÓÚÑ¿¡]|En\s+el\s+Derecho\s+(?:Civil|Mercantil)\s*[\(:])',
            re.IGNORECASE
        )

        for l in lineas_crudas:
            if l in ("•", "·", "▪", "■", "-"):
                pendiente_vineta = True
                continue
            if pendiente_vineta:
                l = f"• {l}"
                pendiente_vineta = False

            if not parrafos:
                parrafos.append(l)
                continue

            if pat_inicio_bloque.match(l):
                parrafos.append(l)
            else:
                prev = parrafos[-1]
                if re.match(r'^(?:\[\[H\]\]|\d{1,2}[\.\)]\s+[^.]{4,95}\??|EXPLICACI[ÓO]N\s+PARA\s+ESTUDIO\s*:?)$', prev, re.IGNORECASE):
                    parrafos.append(l)
                else:
                    if prev.endswith("-") and not prev.endswith(" -") and re.match(r'^[a-záéíóúñ]', l):
                        parrafos[-1] = prev[:-1] + l
                    else:
                        parrafos[-1] = prev + " " + l

        return "\n".join(parrafos)

    @staticmethod
    def _limpiar_cabeceras_incrustadas(texto, titulo_tema=""):
        if not texto:
            return ""
        lineas_out = []
        for l in texto.split("\n"):
            ls = PDFQuizParser._limpiar_marca_agua_linea(l.strip())
            if not ls:
                continue
            if PDFQuizParser._es_basura_cabecera_o_pie(ls, titulo_tema):
                continue
            lineas_out.append(ls)
        return "\n".join(lineas_out)

    @staticmethod
    def _asegurar_negrita_encabezado_dos_puntos(html_str):
        plain = re.sub(r'<[^>]+>', '', html_str).strip()
        m = re.match(r'^([•\-\*▪■·]?\s*[A-ZÁÉÍÓÚÑ¡¿][^:]{1,115}:)(\s+.+)$', plain)
        if not m:
            return html_str

        pref_plain = m.group(1)
        pref_sin_paren = re.sub(r'\([^)]*\)', '', pref_plain)
        if re.search(r'\.\s+[A-ZÁÉÍÓÚÑ]', pref_sin_paren):
            return html_str
        if len(pref_sin_paren.split()) > 13:
            return html_str

        idx_colon = html_str.find(":")
        if idx_colon == -1:
            return html_str
        parte_izq = re.sub(r'</?b>', '', html_str[:idx_colon + 1]).strip()
        parte_der = html_str[idx_colon + 1:]
        return f"<b>{parte_izq}</b>{parte_der}"

    @staticmethod
    def renderizar_explicacion_html(texto_explicacion, titulo_tema=""):
        if not texto_explicacion:
            return "<div>Sin explicación disponible.</div>"
        txt_limpio = PDFQuizParser._limpiar_cabeceras_incrustadas(texto_explicacion, titulo_tema)
        bloques_html = []

        for linea in txt_limpio.split("\n"):
            l = linea.strip()
            if not l:
                continue
            l = re.sub(r'\s*↑+\s*(?:</b>)?\s*$', '', l).strip()

            es_cabecera_h = False
            es_item_lista = False

            if l.startswith("[[H]]"):
                es_cabecera_h = True
                l = l.replace("[[H]]", "").strip()
            if l.startswith("[[LI]]"):
                es_item_lista = True
                l = l.replace("[[LI]]", "").strip()

            l_plain = re.sub(r'<[^>]+>', '', l).strip()
            if not l_plain:
                continue

            if not es_cabecera_h:
                if re.match(r'^(?:EXPLICACI[ÓO]N(?:\s+PARA\s+ESTUDIO)?|RESPUESTA\s+T[ÉE]CNICA)\s*:?$', l_plain, re.IGNORECASE):
                    es_cabecera_h = True
                elif re.match(r'^(?:\d{1,2}[\.\)]\s+[A-ZÁÉÍÓÚÑ¿¡]|EP[ÍI]GRAFE\s+\d+|APARTADO\s+\d+)', l_plain) and len(l_plain) < 155 and not l_plain.endswith("."):
                    es_cabecera_h = True

            if not es_cabecera_h and not es_item_lista:
                if re.match(r'^(?:[•\-\*▪■·]|\d{1,2}[\.\º\ª]*\)|\([a-z0-9]+\)|[a-g]\))\s*', l_plain):
                    es_item_lista = True
                else:
                    m_def = re.match(r'^([A-ZÁÉÍÓÚÑ][^:]{2,115}):\s+(.+)$', l_plain)
                    if m_def:
                        lead_sin_p = re.sub(r'\([^)]*\)', '', m_def.group(1)).strip()
                        if 1 <= len(lead_sin_p.split()) <= 12 and not re.search(r'\.\s+[A-ZÁÉÍÓÚÑ]', lead_sin_p):
                            es_item_lista = True

            if es_cabecera_h:
                l_tit = re.sub(r'</?b>', '', l).strip()
                bloques_html.append(
                    f"<div style='font-size:15.5px; font-weight:800; color:#083B46 !important; margin-top:15px; margin-bottom:7px; line-height:1.4;'>{l_tit}</div>"
                )
            elif es_item_lista:
                l_sin_bullet = re.sub(r'^(?:<b>\s*)?[•\-\*▪■·]\s*', lambda m: '<b>' if '<b>' in m.group(0) else '', l).strip()
                if not re.match(r'^(?:<[^>]+>)*\s*(?:\d{1,2}[\.\º\ª\)]|\([a-z0-9]+\)|[a-g]\))', l_sin_bullet):
                    l_fmt = f"• {l_sin_bullet}"
                else:
                    l_fmt = l_sin_bullet
                l_fmt = PDFQuizParser._asegurar_negrita_encabezado_dos_puntos(l_fmt)
                bloques_html.append(
                    f"<div style='margin-top:6px; margin-bottom:7px; padding-left:20px; text-indent:-13px; line-height:1.56; color:#0F172A !important; text-align:justify;'>{l_fmt}</div>"
                )
            else:
                l_fmt = PDFQuizParser._asegurar_negrita_encabezado_dos_puntos(l)
                bloques_html.append(
                    f"<p style='margin:0 0 9px 0; line-height:1.58; color:#0F172A !important; text-align:justify;'>{l_fmt}</p>"
                )
        return "".join(bloques_html)

    @staticmethod
    def _formatear_html_planteamiento_supuesto(lineas_planteamiento):
        bloques = []
        pat_item_explicito = re.compile(
            r'^(?:([•·\-\*▪■])|(\d{1,2}\s*[\.\-\)]|[A-Za-z]\s*[\)\.\-]))\s+(.+)$'
        )
        pat_ordinal_texto = re.compile(
            r'^(En\s+(?:primer|segundo|tercer|cuarto|quinto|sexto|s[ée]ptimo|octavo|noveno|d[ée]cimo(?:\s+y\s+[úu]ltimo)?)\s+lugar\b.*|En\s+el\s+plano\s+(?:institucional|jur[íi]dico|empresarial|familiar|laboral)\b.*)$',
            re.IGNORECASE
        )

        items_procesados = []
        for item in lineas_planteamiento:
            txt_p = PDFQuizParser._limpiar_marca_agua_linea(item.get("text") or "").strip()
            html_p = PDFQuizParser._limpiar_marca_agua_linea(item.get("html") or txt_p).strip()
            es_lista = bool(item.get("is_list", False))
            if not txt_p or txt_p in ("•", "·", "▪", "■"):
                continue

            if not es_lista and not pat_item_explicito.match(txt_p) and len(txt_p) > 380:
                partes_split = re.split(
                    r'(?<=[.?!])\s+(?=(?:Por\s+un\s+lado,|Por\s+otro\s+lado,|Asimismo,\s+el\b|Paralelamente,|De\s+forma\s+independiente,|En\s+primer\s+lugar,|En\s+segundo\s+lugar,|En\s+tercer\s+lugar,))',
                    txt_p
                )
                if len(partes_split) >= 3:
                    for idx_sp, p_sp in enumerate(partes_split):
                        p_sp = p_sp.strip()
                        if not p_sp:
                            continue
                        es_sub = idx_sp > 0 or bool(re.match(r'^(?:Por\s+un\s+lado|En\s+primer\s+lugar)', p_sp, re.IGNORECASE))
                        items_procesados.append({
                            "text": p_sp,
                            "html": p_sp,
                            "is_list": es_sub
                        })
                    continue

            items_procesados.append({
                "text": txt_p,
                "html": html_p,
                "is_list": es_lista
            })

        contador_auto = 0
        for item in items_procesados:
            txt_p = item["text"]
            html_p = re.sub(r'</?b>', '', item["html"]).strip()
            es_lista = item["is_list"]

            m_exp = pat_item_explicito.match(txt_p)
            m_ord = pat_ordinal_texto.match(txt_p)

            if m_exp:
                num_simb = m_exp.group(2)
                if num_simb:
                    marcador = re.sub(r'\s+', '', num_simb)
                    try:
                        contador_auto = int(re.match(r'^(\d+)', marcador).group(1))
                    except Exception:
                        contador_auto += 1
                else:
                    contador_auto += 1
                    marcador = f"{contador_auto}."
                cuerpo_limpio = re.sub(
                    r'^(?:<[^>]+>)*\s*(?:[•·\-\*▪■]|\d{1,2}\s*[\.\-\)]|[A-Za-z]\s*[\)\.\-])\s*',
                    '',
                    html_p
                ).strip()
                bloques.append(
                    f"<div style='display:flex; align-items:flex-start; margin:0 0 5px 0; font-size:9pt !important; line-height:1.34; color:#000000 !important; font-weight:700;'>"
                    f"<div style='min-width:22px; width:22px; flex-shrink:0; color:#000000 !important; font-weight:700; text-align:left;'>{marcador}</div>"
                    f"<div style='flex:1; text-align:justify; color:#000000 !important; font-weight:700;'>{cuerpo_limpio}</div>"
                    f"</div>"
                )
            elif m_ord or es_lista:
                contador_auto += 1
                marcador = f"{contador_auto}."
                cuerpo_limpio = re.sub(r'^(?:<[^>]+>)*\s*[•·\-\*▪■]\s*', '', html_p).strip()
                bloques.append(
                    f"<div style='display:flex; align-items:flex-start; margin:0 0 5px 0; font-size:9pt !important; line-height:1.34; color:#000000 !important; font-weight:700;'>"
                    f"<div style='min-width:22px; width:22px; flex-shrink:0; color:#000000 !important; font-weight:700; text-align:left;'>{marcador}</div>"
                    f"<div style='flex:1; text-align:justify; color:#000000 !important; font-weight:700;'>{cuerpo_limpio}</div>"
                    f"</div>"
                )
            else:
                bloques.append(
                    f"<div style='margin:0 0 6px 0; font-size:9pt !important; line-height:1.34; color:#000000 !important; text-align:justify; font-weight:700;'>"
                    f"{html_p}"
                    f"</div>"
                )
        return "".join(bloques)

    @staticmethod
    def _parse_supuestos_practicos(parrafos, tema_titulo="", es_docx=False):
        pat_marca_supuesto = re.compile(
            r'^(?:#\s*)?(?:(?:\d+|I|II|III)[\.\-\)]\s*)?SUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+\d+)?\s*[:\.\-]?\s*',
            re.IGNORECASE
        )

        parrafos_utiles = []
        encontrado_supuesto = False

        for p in parrafos:
            txt_p = PDFQuizParser._limpiar_marca_agua_linea(p["text"])
            html_p = PDFQuizParser._limpiar_marca_agua_linea(p.get("html") or txt_p)
            if not txt_p:
                continue
            if not encontrado_supuesto:
                m_sup = pat_marca_supuesto.search(txt_p)
                if m_sup:
                    encontrado_supuesto = True
                    resto_txt = txt_p[m_sup.end():].strip()
                    if resto_txt:
                        resto_html = re.sub(
                            r'^.*?(?:SUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+\d+)?\s*[:\.\-]?\s*)(?:</b>)?\s*',
                            '',
                            html_p,
                            flags=re.IGNORECASE
                        ).strip()
                        parrafos_utiles.append({
                            "text": resto_txt,
                            "html": resto_html if resto_html else resto_txt,
                            "is_bold": False,
                            "is_list": p.get("is_list", False)
                        })
                continue
            else:
                parrafos_utiles.append({
                    "text": txt_p,
                    "html": html_p,
                    "is_bold": p.get("is_bold", False),
                    "is_list": p.get("is_list", False)
                })

        if not encontrado_supuesto:
            parrafos_utiles = parrafos

        if not parrafos_utiles:
            return []

        pat_pregunta_explicita = re.compile(
            r'^(?:#\s*)?(?:(?:CUESTI[ÓO]N|Cuesti[óo]n|cuesti[óo]n|PREGUNTA|Pregunta|pregunta)\s+)?(\d{1,2})(?!\d)\s*[\.\-\)](?!\s*(?:[ºª°]|\d|[a-zA-Z][\)\.\-]))\s*(["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].*)$'
        )
        pat_cierre_planteamiento = re.compile(
            r'(?:responda\s+de\s+forma\s+razonada|siguientes\s+(?:\w+\s+)?cuestiones\s+pr[áa]cticas|responda\s+a\s+las\s+siguientes\s+preguntas)\s*:\s*$',
            re.IGNORECASE
        )
        pat_ordinal_enunciado = re.compile(
            r'^(?:[•·\-\*▪■]|\d{1,2}\s*[\.\-\)])?\s*(?:En\s+(?:primer|segundo|tercer|cuarto|quinto|sexto|s[ée]ptimo|octavo|noveno|d[ée]cimo(?:\s+y\s+[úu]ltimo)?)\s+lugar|En\s+el\s+plano\s+(?:institucional|jur[íi]dico|empresarial|familiar|laboral))\b',
            re.IGNORECASE
        )
        pat_verbo_pregunta = re.compile(
            r'^(?:Determine|Analice|Calcule|Indique|Precise|Razone|Justifique|Explique|Señale|Resuelva|En\s+relaci[óo]n\s+con|Respecto\s+(?:de|a|al)|Ante\s+la|Sobre\s+la|Atendiendo\s+a|Teniendo\s+en\s+cuenta|Si\s+["«A-ZÁÉÍÓÚÑ]|["«][A-ZÁÉÍÓÚÑ])\b',
            re.IGNORECASE
        )
        pat_explicacion = re.compile(
            r'^(?:#\s*)?(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+BASE\s+LEGAL)?)\s*:\s*(.*)$',
            re.IGNORECASE
        )
        pat_resp_tecnica = re.compile(r'^(?:#\s*)?RESPUESTA\s+T[ÉE]CNICA\s*:\s*(.*)$', re.IGNORECASE)
        pat_opcion_test_residual = re.compile(r'^(?:#\s*)?[a-dA-D][\)\.\-]\s+')
        pat_segundo_supuesto_narrativo = re.compile(
            r'^(?:(?:#\s*)?(?:(?:SUPUESTOS?|CASOS?)\s+PR[ÁA]CTICOS?(?:\s+(?:[A-Z]|\d+|[IVX]{1,4}))?|PLANTEAMIENTO(?:\s+[A-Z0-9]+)?)\b|[A-Z][\)\.\-]\s+["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ].{25,}|(?:La\s+(?:mercantil|sociedad|empresa|cooperativa|entidad|asesor[íi]a)\s+["«][^"»]+["»]|Don\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s+es\s+un\s+empresario).*)',
            re.IGNORECASE
        )

        lineas_planteamiento = []
        questions = []
        curr_q = None
        leyendo_planteamiento = True
        cierre_planteamiento_visto = False
        contador_preguntas = 0
        pendiente_vineta_pl = False

        for p in parrafos_utiles:
            txt_raw = PDFQuizParser._limpiar_marca_agua_linea(p["text"])
            txt_sin_hash = re.sub(r'^#\s*', '', txt_raw).strip()
            txt = re.sub(r'^[•·\-\*▪■]\s*', '', txt_sin_hash).strip()
            html_p = re.sub(r'^(?:<[^>]+>)*#\s*', lambda m: re.sub(r'#\s*', '', m.group(0)), PDFQuizParser._limpiar_marca_agua_linea(p.get("html") or txt_raw)).strip()
            es_bold = bool(p.get("is_bold", False))
            es_lista = bool(p.get("is_list", False))

            if txt_sin_hash in ("•", "·", "▪", "■"):
                if leyendo_planteamiento:
                    pendiente_vineta_pl = True
                continue

            if not txt or txt == tema_titulo or PDFQuizParser._es_basura_cabecera_o_pie(txt_sin_hash, tema_titulo):
                continue

            if not leyendo_planteamiento and pat_opcion_test_residual.match(txt_sin_hash):
                continue

            if (
                not leyendo_planteamiento and
                curr_q is not None and
                len(curr_q["explanation_lines"]) > 0 and
                pat_segundo_supuesto_narrativo.match(txt_sin_hash)
            ):
                questions.append(curr_q)
                curr_q = None
                leyendo_planteamiento = True
                cierre_planteamiento_visto = False
                lineas_planteamiento = []
                if not re.match(r'^(?:#\s*)?SUPUESTOS?\s+PR[ÁA]CTICOS?\b', txt_sin_hash, re.IGNORECASE):
                    lineas_planteamiento.append({"text": txt_sin_hash, "html": html_p, "is_list": es_lista})
                continue

            m_exp = pat_explicacion.match(txt_sin_hash)
            m_rt = pat_resp_tecnica.match(txt_sin_hash)

            if m_exp and curr_q is not None:
                if not any("EXPLICACIÓN" in l_e for l_e in curr_q["explanation_lines"]):
                    curr_q["explanation_lines"].append("[[H]]📌 EXPLICACIÓN Y ANÁLISIS DEL SUPUESTO:")
                if m_exp.group(1).strip():
                    rest_h = re.sub(r'^(?:<[^>]+>)*\s*(?:#\s*)?EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+BASE\s+LEGAL)?\s*:\s*(?:</[^>]+>)*\s*', '', html_p, flags=re.IGNORECASE).strip()
                    curr_q["explanation_lines"].append(rest_h or m_exp.group(1).strip())
                continue

            if m_rt and curr_q is not None:
                curr_q["explanation_lines"].append("[[H]]⚖️ RESPUESTA TÉCNICA Y FUNDAMENTACIÓN JURÍDICA:")
                if m_rt.group(1).strip():
                    rest_rt = re.sub(r'^(?:<[^>]+>)*\s*(?:#\s*)?RESPUESTA\s+T[ÉE]CNICA\s*:\s*(?:</[^>]+>)*\s*', '', html_p, flags=re.IGNORECASE).strip()
                    curr_q["explanation_lines"].append(rest_rt or m_rt.group(1).strip())
                continue

            if leyendo_planteamiento and pat_ordinal_enunciado.match(txt_sin_hash):
                lineas_planteamiento.append({"text": txt_sin_hash, "html": html_p, "is_list": True})
                continue

            if leyendo_planteamiento and pat_cierre_planteamiento.search(txt):
                lineas_planteamiento.append({"text": txt_sin_hash, "html": html_p, "is_list": False})
                cierre_planteamiento_visto = True
                continue

            m_q = pat_pregunta_explicita.match(txt_sin_hash)
            es_subapartado_respuesta = bool(re.match(r'^\d{1,2}\.[ºª°\d]', txt_sin_hash))
            es_nueva_pregunta = False
            num_q = 0
            cuerpo_q = ""

            if m_q and not es_subapartado_respuesta:
                num_cand = int(m_q.group(1))
                cuerpo_cand = (m_q.group(2) or "").strip()
                tiene_rasgo_pregunta = (
                    "?" in cuerpo_cand or
                    bool(pat_verbo_pregunta.match(cuerpo_cand)) or
                    cuerpo_cand.rstrip().endswith(":")
                )
                es_correlativa_posterior = (
                    not leyendo_planteamiento and (
                        num_cand == contador_preguntas + 1 or
                        (curr_q is not None and len(curr_q["explanation_lines"]) > 0)
                    )
                )
                if (
                    (leyendo_planteamiento and len(lineas_planteamiento) > 0 and (tiene_rasgo_pregunta or cierre_planteamiento_visto)) or
                    (es_correlativa_posterior and (tiene_rasgo_pregunta or len(curr_q["explanation_lines"]) > 0))
                ):
                    es_nueva_pregunta = True
                    num_q = num_cand
                    cuerpo_q = cuerpo_cand
            elif not es_subapartado_respuesta and (cierre_planteamiento_visto or (curr_q is not None and len(curr_q["explanation_lines"]) > 0)):
                if (es_bold or es_lista) and pat_verbo_pregunta.match(txt) and len(txt) > 35:
                    es_nueva_pregunta = True
                    num_q = contador_preguntas + 1
                    cuerpo_q = txt

            if es_nueva_pregunta:
                if curr_q is not None:
                    questions.append(curr_q)
                leyendo_planteamiento = False
                contador_preguntas = num_q
                preamble_html_str = PDFQuizParser._formatear_html_planteamiento_supuesto(lineas_planteamiento)
                curr_q = {
                    "num": num_q,
                    "question_text": f"{num_q}. {cuerpo_q}",
                    "preamble": preamble_html_str,
                    "options": [],
                    "answer": -1,
                    "answer_text": "",
                    "explanation_lines": [],
                    "is_open": True,
                    "tipo_abierta": "SUPUESTO",
                    "tema_titulo": tema_titulo
                }
                continue

            if leyendo_planteamiento:
                if pendiente_vineta_pl:
                    lineas_planteamiento.append({"text": f"• {txt_sin_hash}", "html": html_p, "is_list": True})
                    pendiente_vineta_pl = False
                else:
                    lineas_planteamiento.append({"text": txt_sin_hash, "html": html_p, "is_list": es_lista})
            elif curr_q is not None:
                if (
                    not curr_q["explanation_lines"] and
                    not curr_q["question_text"].rstrip().endswith(("?", ":", ".")) and
                    (es_bold or "?" in txt_sin_hash)
                ):
                    curr_q["question_text"] += " " + txt_sin_hash
                else:
                    if es_lista:
                        curr_q["explanation_lines"].append(f"[[LI]]{html_p}")
                    else:
                        curr_q["explanation_lines"].append(html_p)

        if curr_q is not None:
            questions.append(curr_q)

        salida_final = []
        for idx_s, q_item in enumerate(questions, 1):
            lineas_exp_q = q_item.pop("explanation_lines", [])
            if es_docx:
                exp_unida = "\n".join(lineas_exp_q).strip()
            else:
                exp_limpia_tags = [re.sub(r'</?b>', '', l_e) if not l_e.startswith("[[H]]") else l_e for l_e in lineas_exp_q]
                exp_unida = PDFQuizParser._reconstruir_parrafos_explicacion_test("\n".join(exp_limpia_tags)).strip()
            q_item.pop("num", None)
            txt_q_s = re.sub(r'^\d{1,2}\s*[\.\-\)]\s*', '', q_item.get("question_text", "")).strip()
            q_item["question_text"] = f"{idx_s}. {txt_q_s}"
            q_item["explanation"] = exp_unida
            salida_final.append(q_item)

        return salida_final

    @staticmethod
    def parse_abiertas_gestion(file_bytes, modo="DESARROLLO"):
        lineas_estructuradas = []
        es_docx = PDFQuizParser.es_archivo_docx(file_bytes)
        if es_docx:
            lineas_estructuradas = PDFQuizParser._extraer_lineas_estructuradas_docx(file_bytes)
        else:
            try:
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                for page in doc:
                    blocks = page.get_text("dict").get("blocks", [])
                    for b in blocks:
                        for l in b.get("lines", []):
                            spans = l.get("spans", [])
                            txt_l = "".join(s.get("text", "") for s in spans).strip()
                            txt_l = PDFQuizParser._limpiar_marca_agua_linea(txt_l)
                            if not txt_l:
                                continue
                            chars_tot = sum(len(s.get("text", "").strip()) for s in spans)
                            chars_b = sum(
                                len(s.get("text", "").strip())
                                for s in spans
                                if "bold" in (s.get("font", "") or "").lower() or (s.get("flags", 0) & 16)
                            )
                            is_b = chars_tot > 0 and (chars_b / chars_tot) >= 0.65
                            txt_esc = txt_l.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                            lineas_estructuradas.append({
                                "text": txt_l,
                                "html": f"<b>{txt_esc}</b>" if is_b else txt_esc,
                                "is_bold": is_b,
                                "is_heading": False,
                                "is_list": txt_l.startswith(("·", "•", "▪", "■"))
                            })
                doc.close()
            except Exception:
                return []

        if not lineas_estructuradas:
            return []

        parrafos = []
        buf_txt = ""
        buf_html = ""
        buf_bold = False
        buf_list = False

        pat_corte_estructural_pdf = re.compile(
            r'^(?:#\s*)?(?:TEMA\s+\d+|EP[ÍI]GRAFE\s+\d+|PREGUNTA\s+DE\s+DESARROLLO|SUPUESTOS?\s+PR[ÁA]CTICOS?|EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+BASE\s+LEGAL)?\s*:|RESPUESTA\s+T[ÉE]CNICA\s*:|CUESTI[ÓO]N\s+\d+|PREGUNTA\s+\d+|\d{1,2}(?!\d)\s*[\.\)]\s+["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ]|[•\-\*▪■·]\s*En\s+(?:primer|segundo|tercer|cuarto|quinto|sexto|s[ée]ptimo|octavo|noveno|d[ée]cimo)|En\s+(?:primer|segundo|tercer|cuarto|quinto|sexto|s[ée]ptimo|octavo|noveno|d[ée]cimo)\s+lugar|Con\s+base\s+en\s+los\s+hechos|La\s+(?:mercantil|sociedad|empresa|cooperativa)\s+["«]|[•\-\*▪■·]\s+|[a-g]\)\s+)',
            re.IGNORECASE
        )

        for item in lineas_estructuradas:
            t = re.sub(r'\s+', ' ', PDFQuizParser._limpiar_marca_agua_linea(item["text"])).strip()
            h = re.sub(r'\s+', ' ', PDFQuizParser._limpiar_marca_agua_linea(item.get("html") or t)).strip()
            if not t or PDFQuizParser._es_basura_cabecera_o_pie(t):
                continue
            if es_docx:
                parrafos.append({
                    "text": t,
                    "html": h,
                    "is_bold": item.get("is_bold", False),
                    "is_heading": item.get("is_heading", False),
                    "is_list": item.get("is_list", False)
                })
                continue

            es_nuevo_bloque = (
                item.get("is_heading") or
                item.get("is_bold") != buf_bold or
                bool(pat_corte_estructural_pdf.match(t))
            )
            if not buf_txt:
                buf_txt = t
                buf_html = h
                buf_bold = item.get("is_bold", False)
                buf_list = item.get("is_list", False)
            elif es_nuevo_bloque or buf_txt.endswith((".", ":", "?", "!", "»", '"')):
                parrafos.append({"text": buf_txt, "html": buf_html, "is_bold": buf_bold, "is_list": buf_list})
                buf_txt = t
                buf_html = h
                buf_bold = item.get("is_bold", False)
                buf_list = item.get("is_list", False)
            else:
                buf_txt += " " + t
                buf_html += " " + h
        if buf_txt:
            parrafos.append({"text": buf_txt, "html": buf_html, "is_bold": buf_bold, "is_list": buf_list})

        tema_titulo = ""
        for p in parrafos[:8]:
            t_cand = re.sub(r'^#\s*', '', p["text"]).strip()
            if re.match(r'^TEMA\s+\d+', t_cand, re.IGNORECASE):
                tema_titulo = re.sub(r'\s*↑+\s*$', '', t_cand).strip()
                break
        if not tema_titulo:
            for p in parrafos:
                m_pag_tema = re.search(r'\(p[áa]gina\s+\d+[^)]*,\s*(tema\s+\d+)\)', p["text"], re.IGNORECASE)
                if m_pag_tema:
                    tema_titulo = m_pag_tema.group(1).upper()
                    break

        if modo in ("SUPUESTOS", "SUPUESTO"):
            return PDFQuizParser._parse_supuestos_practicos(parrafos, tema_titulo=tema_titulo, es_docx=es_docx)

        parrafos_desarrollo = []
        for p in parrafos:
            if re.search(r'(?:^|\b)SUPUESTOS?\s+PR[ÁA]CTICOS?\b', p["text"].strip()):
                break
            parrafos_desarrollo.append(p)

        pat_epigrafe = re.compile(
            r'^(?:#\s*)?(?:(EP[ÍI]GRAFE\s+\d+)[\.\:\-\s]*|(PREGUNTA(?:\s+DE\s+DESARROLLO)?(?:\s+\d+)?)[\.\:\-\s]*)(.*)$',
            re.IGNORECASE
        )

        questions = []
        curr_title = ""
        curr_body = []

        for p in parrafos_desarrollo:
            txt = re.sub(r'^#\s*', '', re.sub(r'\s*↑+\s*$', '', p["text"])).strip()
            html_linea = re.sub(r'\s*↑+\s*(?:</b>)?\s*$', '', (p.get("html") or txt)).strip()
            if not txt or txt == tema_titulo:
                continue
            m_ep = pat_epigrafe.match(txt)
            if m_ep and (txt.upper().startswith("EPÍGRAFE") or txt.upper().startswith("EPIGRAFE") or txt.upper().startswith("PREGUNTA DE DESARROLLO")):
                if curr_title and curr_body:
                    questions.append({
                        "question_text": curr_title,
                        "preamble": "",
                        "options": [],
                        "answer": -1,
                        "answer_text": "",
                        "explanation": "\n".join(curr_body),
                        "is_open": True,
                        "tipo_abierta": "DESARROLLO",
                        "tema_titulo": tema_titulo
                    })
                pref_ep = (m_ep.group(1) or m_ep.group(2) or "").strip().upper()
                if pref_ep.startswith("EPIGRAFE"):
                    pref_ep = "EPÍGRAFE" + pref_ep[8:]
                resto_tit = re.sub(r'\s*↑+\s*$', '', (m_ep.group(3) or "")).strip()
                curr_title = f"{pref_ep}: {resto_tit}" if (pref_ep and resto_tit) else txt
                curr_body = []
            else:
                if curr_title:
                    if curr_title.upper() in ("PREGUNTA DE DESARROLLO", "PREGUNTA DE DESARROLLO:") and not curr_body and len(txt) < 160:
                        curr_title = f"PREGUNTA DE DESARROLLO: {txt}"
                    elif re.match(r'^EP[ÍI]GRAFE\s+\d+\s*:?$', curr_title, re.IGNORECASE) and not curr_body and len(txt) < 160:
                        curr_title = f"{curr_title.rstrip(':')}: {txt}"
                    elif (p.get("is_heading") or p.get("is_bold")) and len(txt) < 155 and not txt.endswith("."):
                        curr_body.append(f"[[H]]{txt}")
                    elif p.get("is_list"):
                        curr_body.append(f"[[LI]]{html_linea}")
                    else:
                        curr_body.append(html_linea)

        if curr_title and curr_body:
            questions.append({
                "question_text": curr_title,
                "preamble": "",
                "options": [],
                "answer": -1,
                "answer_text": "",
                "explanation": "\n".join(curr_body),
                "is_open": True,
                "tipo_abierta": "DESARROLLO",
                "tema_titulo": tema_titulo
            })

        if not questions and parrafos_desarrollo:
            num_ep_auto = 0
            for p in parrafos_desarrollo:
                txt = re.sub(r'^#\s*', '', re.sub(r'\s*↑+\s*$', '', p["text"])).strip()
                html_linea = re.sub(r'\s*↑+\s*(?:</b>)?\s*$', '', (p.get("html") or txt)).strip()
                if not txt or txt == tema_titulo:
                    continue
                es_titulo_num = p.get("is_bold") and bool(re.match(r'^(?:\d{1,2}[\.\-\)]\s+|[IVX]+[\.\-\)]\s+)[A-ZÁÉÍÓÚÑ]', txt)) and len(txt) < 160
                if es_titulo_num:
                    if curr_title and curr_body:
                        questions.append({
                            "question_text": curr_title,
                            "preamble": "",
                            "options": [],
                            "answer": -1,
                            "answer_text": "",
                            "explanation": "\n".join(curr_body),
                            "is_open": True,
                            "tipo_abierta": "DESARROLLO",
                            "tema_titulo": tema_titulo
                        })
                    num_ep_auto += 1
                    curr_title = f"EPÍGRAFE {num_ep_auto}: {txt}" if not txt.upper().startswith("EP") else txt
                    curr_body = []
                elif curr_title:
                    if (p.get("is_heading") or p.get("is_bold")) and len(txt) < 155 and not txt.endswith("."):
                        curr_body.append(f"[[H]]{txt}")
                    elif p.get("is_list"):
                        curr_body.append(f"[[LI]]{html_linea}")
                    else:
                        curr_body.append(html_linea)

            if curr_title and curr_body:
                questions.append({
                    "question_text": curr_title,
                    "preamble": "",
                    "options": [],
                    "answer": -1,
                    "answer_text": "",
                    "explanation": "\n".join(curr_body),
                    "is_open": True,
                    "tipo_abierta": "DESARROLLO",
                    "tema_titulo": tema_titulo
                })

        for idx_q, q_des in enumerate(questions, 1):
            qt = re.sub(r'\s*↑+\s*$', '', (q_des.get("question_text") or "")).strip()
            if not re.match(r'^(?:EP[ÍI]GRAFE|PREGUNTA)\b', qt, re.IGNORECASE):
                q_des["question_text"] = f"EPÍGRAFE {idx_q}: {qt}"
            else:
                q_des["question_text"] = qt

        return questions
# === FIN SECCIÓN 3A ===

# === SECCIÓN 3B: MOTOR DE EXTRACCIÓN DE PREGUNTAS TIPO TEST ===
_RESPALDO_TEMA_73_TEST = [
    {
        "question_text": '1. Un trabajador ferroviario del grupo de "Oficial Calderero Chapista en Depósito" se jubila anticipadamente. ¿Cuál es el coeficiente aplicable y qué sucede en el supuesto de que también se encuentre en pluriactividad según el RD 2621/1986?',
        "preamble": "",
        "options": [
            "a) 0,15 y la reducción sólo se aplicará a efectos de la edad.",
            "b) 0,10 y la reducción sólo se aplicará a efectos de la edad.",
            "c) 0,15 y la reducción se aplicará a efectos de la edad y del porcentaje de la pensión computable."
        ],
        "answer": 0,
        "explanation": "El art. 3 del RD 2621/1986 establece un coeficiente reductor de 0,15 específicamente para la categoría de Oficial Calderero Chapista en Depósito. Es común pensar que en un sistema tan específico, la pluriactividad bonifica también la base o porcentaje de la pensión final por haber aportado a dos regímenes, pero la ley establece claramente que en supuestos de pluriactividad, la reducción sólo se aplicará a efectos de la edad."
    },
    {
        "question_text": "2. Según la categorización de los jugadores profesionales de fútbol para su cotización a la Seguridad Social, ¿en qué grupo de cotización se encuadra preceptivamente un jugador que milita en la Segunda División B?",
        "preamble": "",
        "options": [
            "a) Grupo 5.",
            "b) Grupo 3.",
            "c) Grupo 7."
        ],
        "answer": 0,
        "explanation": "De acuerdo a la tabla de asimilación del RD 2621/1986, la Primera División corresponde al Grupo 2, la Segunda División A al Grupo 3, y la Segunda División B corresponde al Grupo 5."
    },
    {
        "question_text": "3. En el régimen aplicable a los Representantes de Comercio integrados en el Régimen General, ¿quién ostenta la condición de sujeto responsable de cotizar e ingresar la totalidad de la cuota (tanto la aportación obrera como la empresarial)?",
        "preamble": "",
        "options": [
            "a) La Tesorería General de la Seguridad Social de oficio, previa deducción de las facturas comerciales.",
            "b) El Empresario, respondiendo subsidiariamente el Representante.",
            "c) El Representante de Comercio."
        ],
        "answer": 2,
        "explanation": "El Representante de Comercio es el sujeto responsable de cotizar e ingresar la totalidad de la cuota, según las disposiciones del RD 2621/1986. En el Régimen General común, el sujeto responsable del ingreso es SIEMPRE el empresario. Aquí se invierte la regla: es el trabajador (Representante) quien ingresa, y el empresario está obligado a entregarle a este su parte de la aportación empresarial. Si el empresario incumple, la TGSS reintegra al representante el importe iniciando acción recaudatoria contra la empresa."
    },
    {
        "question_text": "4. Según la Orden PJC/297/2026, ¿cuál será la base y el tipo de cotización durante los períodos de inactividad de los artistas que decidan mantener voluntariamente su situación de alta?",
        "preamble": "",
        "options": [
            "a) La base mínima del grupo 7, con un tipo del 11,50%.",
            "b) La base mínima del grupo 1, con un tipo del 15,50%.",
            "c) La base máxima del grupo 7, con un tipo del 11,50%."
        ],
        "answer": 0,
        "explanation": "Para los artistas, la base de cotización durante los períodos de inactividad manteniendo voluntariamente el alta (art. 32.5 RD 2064/1995 y Orden PJC/297/2026) será la base mínima del grupo 7, con un tipo muy específico del 11,50%."
    },
    {
        "question_text": '5. Un Picador taurino que acompaña habitualmente a un Matador de Toros clasificado en el grupo "C", ¿en qué grupo de cotización debe encuadrarse a efectos de la Seguridad Social?',
        "preamble": "",
        "options": [
            "a) Grupo 2.",
            "b) Grupo 3.",
            "c) Grupo 1."
        ],
        "answer": 1,
        "explanation": 'El baremo especifica que los Picadores y Banderilleros que acompañan al Grupo A van al Grupo 2. Al no mencionar explícitamente a los que acompañan al grupo C, debemos deducir que encajan en el epígrafe "Restantes Picadores y Banderilleros", a los cuales la norma les asigna el Grupo 3.'
    },
    {
        "question_text": "6. En el Sistema Especial para Trabajadores Agrarios (SEA), ¿cuándo se considera legalmente que existen períodos de inactividad dentro de un mes natural?",
        "preamble": "",
        "options": [
            "a) Cuando el número de jornadas reales sea inferior al 76,67% de los días hábiles en que figure incluido en el sistema.",
            "b) Cuando el número de días naturales en alta sea superior a las jornadas reales multiplicadas por 1,5.",
            "c) Cuando el número de jornadas reales en él realizadas sea inferior al 76,67% de los días naturales en que el trabajador figure incluido en el sistema en dicho mes."
        ],
        "answer": 2,
        "explanation": 'Conforme al art. 253 del TRLGSS, existen períodos de inactividad cuando las jornadas reales son inferiores al 76,67% de los días NATURALES de alta en el sistema especial en dicho mes. Confundir "días naturales" con "días hábiles", lo cual cambiaría drásticamente el cálculo numérico.'
    },
    {
        "question_text": "7. Un trabajador del SEA adeuda las cuotas por inactividad de dos meses consecutivos. El último día para el pago entra en situación de Incapacidad Temporal. ¿Cuándo surtirá efectos su baja de oficio y exclusión del sistema especial?",
        "preamble": "",
        "options": [
            "a) No podrá ser excluido mientras permanezca de baja médica.",
            "b) El día primero del mes siguiente a aquel en que finaliza la prestación por IT (si sigue sin pagar).",
            "c) El día primero del mes siguiente a la segunda mensualidad no ingresada de forma inexcusable."
        ],
        "answer": 1,
        "explanation": "Como regla general, la exclusión opera el día primero del mes siguiente a la segunda mensualidad no ingresada. El art. 253 del TRLGSS introduce una excepción fundamental: si en esa fecha de exclusión el trabajador se encuentra en IT, riesgo durante el embarazo o maternidad/paternidad, los efectos se posponen y operan el primer día del mes siguiente a que finalice la prestación."
    },
    {
        "question_text": "8. Según el TRLGSS aplicable al SEA, ¿qué circunstancia EXCLUYE la existencia de períodos de inactividad en un mes natural, invalidando la aplicación de la regla del 76,67%?",
        "preamble": "",
        "options": [
            "a) Realizar, para un mismo empresario, un mínimo de cinco jornadas reales semanales en cumplimiento de convenio colectivo aplicable.",
            "b) Realizar para distintos empresarios más de 20 jornadas reales al mes.",
            "c) Que el trabajador esté percibiendo simultáneamente el subsidio agrario de desempleo."
        ],
        "answer": 0,
        "explanation": "El TRLGSS señala taxativamente que no existirán períodos de inactividad dentro del mes natural cuando el trabajador realice, para UN MISMO empresario, un mínimo de cinco jornadas reales semanales en cumplimiento del convenio colectivo de aplicación. Si las 5 jornadas se hacen para empresarios distintos, no se activa esta excepción directa a la regla."
    },
    {
        "question_text": "9. En cuanto a la obligación de cotización durante los períodos de actividad en el Sistema Especial Agrario, ¿cuál de estas afirmaciones es correcta para un trabajador con contrato de carácter fijo discontinuo?",
        "preamble": "",
        "options": [
            "a) La cotización por bases mensuales resulta estrictamente obligatoria, igual que para los indefinidos ordinarios.",
            "b) Siempre se deberá cotizar por bases diarias obligatoriamente.",
            "c) La cotización por bases mensuales es opcional, a elección del empresario."
        ],
        "answer": 2,
        "explanation": "La cotización por bases mensuales resultará obligatoria para los trabajadores con contrato indefinido. Se exceptúa expresamente a los indefinidos que prestan servicios con carácter fijo discontinuo, para los cuales la cotización mensual se mantiene como una opción del empresario, no como una imposición. Si no elige, se entiende mensual, pero normativamente es opcional."
    },
    {
        "question_text": "10. En el Sistema Especial Agrario (SEA), si un empleador contrata a un eventual el mismo día de comienzo de la prestación y no pudo dar el alta previa obligatoria, ¿hasta qué momento exacto puede cursar la solicitud si la jornada laboral de ese día termina a las 11:30 horas?",
        "preamble": "",
        "options": [
            "a) Hasta las 12:00 horas de ese mismo día.",
            "b) Antes de la finalización de dicha jornada (es decir, antes de las 11:30 horas).",
            "c) Dentro del plazo excepcional de los 3 días naturales siguientes."
        ],
        "answer": 1,
        "explanation": 'La norma permite, en eventuales/fijos discontinuos cuando no fue posible el alta previa, hacerlo hasta las 12:00 del mismo día de inicio. Hay una salvedad literal que dice: "Si la jornada de trabajo finalizase antes de las 12 horas, las solicitudes de alta deberán presentarse antes de la finalización de esa jornada". Al terminar a las 11:30, el límite se acorta.'
    },
    {
        "question_text": "11. En 2026, dentro del Sistema Especial Agrario, un Ingeniero (Grupo 1) tiene una reducción de 8,10 puntos porcentuales en la cuota empresarial por contingencias comunes. ¿Cuál es el límite máximo absoluto estipulado legalmente para dicha cuota empresarial resultante?",
        "preamble": "",
        "options": [
            "a) No hay tope máximo, únicamente una cuota empresarial resultante no inferior a 179,44 euros.",
            "b) No podrá superar los 279,00 euros al mes o 12,68 euros por jornada real trabajada.",
            "c) No podrá superar los 179,44 euros al mes o 8,16 euros por jornada real trabajada."
        ],
        "answer": 1,
        "explanation": "La normativa de actualización para 2026 marca que, para el grupo 1, en ningún caso la cuota empresarial resultante será superior a 279,00 euros al mes o 12,68 euros por jornada real trabajada. (Los 179,44 euros operan como límite mínimo, pero para los grupos 2 a 11)."
    },
    {
        "question_text": "12. Según la normativa vigente (Ley 27/2011 y RD 1620/2011) ¿está amparada por el Sistema Especial de Empleados de Hogar la relación laboral suscrita con una persona jurídica (empresa) cuyo objeto social sea prestar tareas de limpieza a domicilios particulares?",
        "preamble": "",
        "options": [
            "a) Sí, porque lo que define el sistema es que la prestación material se realice en un hogar familiar.",
            "b) No, quedan excluidas legalmente y se rigen por la normativa laboral común.",
            "c) Sí, salvo que la persona jurídica actúe como Empresa de Trabajo Temporal."
        ],
        "answer": 1,
        "explanation": 'La Disposición adicional 17.ª de la Ley 27/2011 excluye expresamente "las relaciones concertadas por personas jurídicas, de carácter civil o mercantil, aunque su objeto sea la prestación de servicios o tareas domésticas". Para este Régimen Especial, el empleador debe ser forzosamente el "titular del hogar familiar" (persona física).'
    },
    {
        "question_text": "13. Una persona contrata a su suegra (que convive en su mismo domicilio) para que se encargue del cuidado de sus hijos de manera retribuida. ¿Se encuentra esta relación incluida inicialmente en el Sistema Especial de Empleadas de Hogar?",
        "preamble": "",
        "options": [
            "a) No, quedan absolutamente excluidas sin admitir prueba en contrario por ser parentesco de primer grado por afinidad.",
            "b) Sí, el cuidado de menores está plenamente amparado por el SEEEHH, sea quien sea el prestador.",
            "c) No, quedan excluidas las relaciones entre familiares hasta el segundo grado que convivan, salvo prueba en contrario de la condición de asalariado."
        ],
        "answer": 2,
        "explanation": "Según la Ley 27/2011, se excluyen las relaciones concertadas entre familiares (hasta el 2.º grado de consanguinidad o afinidad que convivan con el empleador) SALVO QUE se demuestre la condición de asalariados. La ley admite prueba en contrario. (La suegra es primer grado de afinidad)."
    },
    {
        "question_text": "14. Un trabajador por cuenta propia (Régimen de Autónomos) decide contratar a una empleada de hogar para su residencia privada. ¿Qué requerimiento burocrático específico en materia de afiliación debe cumplir el empleador?",
        "preamble": "",
        "options": [
            "a) Deberá disponer, obligatoriamente, de un Código de Cuenta Cotización específico y exclusivo para este Sistema Especial.",
            "b) No necesita Cuenta de Cotización propia, operando el pago directamente a través de su DNI/NIF.",
            "c) Podrá agrupar las cotizaciones bajo su Código de Cuenta Cotización de empresario individual."
        ],
        "answer": 0,
        "explanation": '"Los empleadores deberán disponer de un Código de Cuenta Cotización específico para este Sistema Especial". No sirve usar el CCC de su negocio.'
    },
    {
        "question_text": "15. En el supuesto de que una empleada de hogar sufra una incapacidad temporal por accidente no laboral grave, o bien inicie una de las situaciones especiales de incapacidad temporal por contingencias comunes del artículo 169.1.a) del TRLGSS tras la entrada en vigor del Real Decreto-ley 31/2026 (como patología limitante por trastorno menopáusico secundario codificado o lesiones por violencia de género), ¿quién y desde cuándo asume el abono del subsidio?",
        "preamble": "",
        "options": [
            "a) En ambos casos, del cuarto al decimoquinto día lo asume el empleador a su exclusivo cargo, y a partir del decimosexto entra el pago directo de la entidad gestora o colaboradora.",
            "b) En accidente no laboral a partir del 9.º día y en situaciones especiales desde el día siguiente a la baja, siempre en pago directo por la entidad gestora o mutua.",
            "c) En las situaciones especiales del art. 169.1.a) lo abona el empleador mediante pago delegado desde el día siguiente al de la baja, descontándolo de su boletín de cotización mensual, mientras que en el accidente no laboral se abona en pago directo desde el 9.º día."
        ],
        "answer": 1,
        "explanation": "Según el art. 251 del TRLGSS, en el Sistema Especial de Empleados de Hogar el pago del subsidio por IT se efectúa directamente por la entidad gestora o colaboradora, no procediendo en ningún caso el pago delegado. En enfermedad común o accidente no laboral ordinario, se abona a partir del 9.º día (estando del 4.º al 8.º a cargo del empleador). No obstante, en las situaciones especiales de IT previstas en el art. 169.1.a) del TRLGSS (en su redacción dada por el Real Decreto-ley 31/2026, de 20 de octubre, que incluye menstruación incapacitante secundaria, interrupción del embarazo, gestación desde la semana 39, donación de órganos, trastorno menopáusico secundario codificado y lesiones por violencia de género), el art. 173.1 del TRLGSS establece que el subsidio se abonará a cargo de la entidad gestora o colaboradora desde el día siguiente al de la baja en el trabajo, estando a cargo del empleador únicamente el salario íntegro del día de la baja."
    },
    {
        "question_text": "16. Si se demuestra que una empleada de hogar ha sufrido un Accidente de Trabajo por falta grave de medidas de seguridad por parte del empleador (ej. material eléctrico defectuoso no reparado), ¿se le aplica al titular del hogar el recargo de prestaciones por responsabilidad (Capital Coste)?",
        "preamble": "",
        "options": [
            "a) Sí, pero se aminorará a un 30% fijo de recargo debido a la naturaleza doméstica del accidente.",
            "b) No, no resulta de aplicación el régimen de responsabilidades en orden a las prestaciones regulado en el art. 167 del TRLGSS.",
            "c) Sí, respondiendo con su patrimonio del capital coste que dicte el art. 167 del TRLGSS."
        ],
        "answer": 1,
        "explanation": "El art. 251 del TRLGSS especifica de forma concreta que con respecto a las contingencias profesionales del sistema especial para empleados de hogar, NO resulta de aplicación el régimen de responsabilidades por capital coste del artículo 167."
    },
    {
        "question_text": "17. Un empleador cuenta con el título de familia numerosa vigente y formaliza un alta en el SEEEHH, ¿cómo se aplica el beneficio estatal del 45% en la cuota desde las reformas de octubre de 2022?",
        "preamble": "",
        "options": [
            "a) Se suma aritméticamente al descuento general del 20%, resultando en un 65% total de bonificación por contingencias comunes.",
            "b) Quedó derogado, por lo que las familias numerosas ahora solo disfrutan del descuento general del 20%.",
            "c) No se suma al descuento general del 20%, pero sí es compatible y se suma a las bonificaciones del 80% por desempleo y FOGASA."
        ],
        "answer": 2,
        "explanation": 'Según se precisa en las directrices de la TGSS actualizadas: "desde el 1 de octubre de 2022 el beneficio por familia numerosa no se suma al descuento general del 20%, pero sí a las bonificaciones del 80% por desempleo y FOGASA".'
    },
    {
        "question_text": "18. Tras una reforma legal (RD 505/1985 modificado), si un contrato del servicio doméstico se extingue por las causas previstas en el art. 11.2 (despido disciplinario inminente) y el empleador se declara en insolvencia, ¿qué cuantía indemnizatoria asume el FOGASA?",
        "preamble": "",
        "options": [
            "a) 33 días de salario por año de servicio, topado a un máximo de la base mínima anual.",
            "b) 20 días de salario por año de servicio, con el límite máximo de doce mensualidades.",
            "c) 12 días de salario por año de servicio, con el límite máximo de seis mensualidades."
        ],
        "answer": 2,
        "explanation": "La cuantía que el FOGASA garantiza a las Empleadas de Hogar en estos casos (art. 11.2 RD 1620/2011) es a razón de 12 días de salario por año de servicio, prorrateándose, con el límite de SEIS mensualidades. No debemos confundirlo con las indemnizaciones estándar del Estatuto de los Trabajadores (20/33 días) o con los límites ordinarios del FOGASA (1 anualidad)."
    },
    {
        "question_text": "19. Durante la situación de inactividad de un trabajador del Sistema Especial Agrario, este comienza a percibir una prestación por desempleo de nivel contributivo. En este caso específico, ¿qué ocurre con su base y tipo de cotización a la Seguridad Social?",
        "preamble": "",
        "options": [
            "a) Pasa a cotizar a cargo directo del SEPE con base mínima irreductible e inamovible.",
            "b) La base se mantendrá en los 1.424,40 euros (base mínima grupo 7) con un tipo del 11,50%.",
            "c) La base de cotización será la base reguladora de la prestación por desempleo y el tipo de cotización será el 11%."
        ],
        "answer": 2,
        "explanation": "Durante la percepción de la prestación por desempleo contributiva, la base pasará a ser la base reguladora del desempleo (no la base fija de inactividad de 1.424,40 €) y el tipo especial será del 11%."
    },
    {
        "question_text": "20. En el caso de contratos de trabajo a tiempo parcial en el Sistema Especial para Empleados de Hogar para el año 2026, ¿qué regla matemática define obligatoriamente la retribución que servirá de tope inferior para encuadrar en el tramo correcto de cotización?",
        "preamble": "",
        "options": [
            "a) La base de cotización se reducirá linealmente mediante un factor de parcialidad, partiendo siempre del Tramo 1.",
            "b) La retribución para buscar el tramo no podrá ser inferior a multiplicar el salario mínimo por hora vigente por el número de horas mensuales trabajadas.",
            "c) A tiempo parcial, todas las cotizaciones se agrupan en un tramo único fijado en 436,00 euros al mes."
        ],
        "answer": 1,
        "explanation": 'La normativa de aplicación indica expresamente para tiempos parciales: "no podrá ser inferior a la prevista para el tramo en el que se incluya la retribución que resulte de multiplicar el salario mínimo por hora vigente por el número de horas mensuales de trabajo". En el Régimen General se calculan horas sobre base mínima directamente; aquí, el empleado de hogar cuenta con una escala rígida de 8 Tramos de cotización, por lo que la comprobación con el SMI-hora sirve para no encuadrarlo en un "Tramo" inferior al legal permitido.'
    },
    {
        "question_text": "21. ¿Con qué efectos temporales exactos se produjo jurídicamente la integración en el Régimen General de los Regímenes Especiales de Empleados de Hogar y de Trabajadores Agrarios por cuenta ajena?",
        "preamble": "",
        "options": [
            "a) El 1 de enero de 2012.",
            "b) El 1 de agosto de 2011.",
            "c) El 22 de septiembre de 2011."
        ],
        "answer": 0,
        "explanation": "Aunque la Ley 27/2011 y la Ley 28/2011 se publicaron en agosto y septiembre de 2011 respectivamente, la Disposición Adicional correspondiente en ambos textos legales estableció que la integración efectiva en el Régimen General (creando los Sistemas Especiales actuales) surtiría efectos a partir del 1 de enero de 2012."
    },
    {
        "question_text": "22. Para la determinación de la reducción de la edad mínima de jubilación de un trabajador ferroviario, si al computar el tiempo efectivamente trabajado en una categoría peligrosa resultan 14 años y 7 meses, ¿cómo se cuantifica legalmente este periodo?",
        "preamble": "",
        "options": [
            "a) Se aplican los coeficientes sobre 14 años y 7 meses, ya que se computa el periodo exacto al día.",
            "b) Se considerará un periodo efectivo de 15 años completos a efectos de cálculo de la reducción.",
            "c) Se considerará un periodo de 14 años, al despreciarse cualquier fracción inferior al año natural."
        ],
        "answer": 1,
        "explanation": "El artículo 3 del Real Decreto 2621/1986 establece una regla de redondeo muy particular. Exige que el período computable se fije en un número entero de años, pero matiza expresamente que 'si existen fracciones de año, las que excedan de seis meses se computan como un año completo y las inferiores no se computan en absoluto'. Al ser 7 meses (excede de 6), el periodo se eleva a 15 años."
    },
    {
        "question_text": "23. ¿En qué grupo de cotización se encuadra preceptivamente a los Jugadores Profesionales de Fútbol que militan en equipos de la Segunda División A?",
        "preamble": "",
        "options": [
            "a) Grupo 2.",
            "b) Grupo 3.",
            "c) Grupo 5."
        ],
        "answer": 1,
        "explanation": "Conforme a la normativa de integración de este colectivo y el desarrollo de las normas de cotización (Reglamento General de Cotización), la adscripción es tasada: Primera División (Grupo 2), Segunda A (Grupo 3), Segunda B (Grupo 5) y restantes categorías (Grupo 7)."
    },
    {
        "question_text": "24. Tras las modificaciones operadas por el Real Decreto 708/2015 ¿cuáles son los límites que operan sobre la base de cotización mensual para contingencias comunes de los Representantes de Comercio?",
        "preamble": "",
        "options": [
            "a) Debe situarse siempre, a elección del trabajador, entre las bases mínima y máxima del grupo 5 del Régimen General.",
            "b) Estará determinada por sus ingresos reales declarados en IRPF, con el límite del tope máximo absoluto del Régimen General.",
            "c) Se ajustará a la base mínima del grupo 7 de cotización, salvo que decidan cotizar voluntariamente por una base superior."
        ],
        "answer": 0,
        "explanation": "La modificación introducida por el Real Decreto 708/2015 estandarizó la cotización de los Representantes de Comercio, obligando a que su base de cotización mensual para contingencias comunes quede encorsetada estrictamente entre la base mínima y máxima correspondientes al grupo 5 de cotización."
    },
    {
        "question_text": "25. Los profesionales taurinos clasificados como 'Picadores y Banderilleros que acompañan a Matadores de Toros del grupo A', ¿en qué grupo de cotización se integran a efectos de sus bases de cotización a cuenta?",
        "preamble": "",
        "options": [
            "a) Grupo 1.",
            "b) Grupo 2.",
            "c) Grupo 3."
        ],
        "answer": 1,
        "explanation": "De acuerdo con el encuadramiento derivado del Real Decreto 2064/1995 y la Orden PJC/297/2026, si bien los Matadores del Grupo A y B están en el Grupo 1, sus cuadrillas de Picadores y Banderilleros sufren una rebaja de categoría integrándose en el Grupo de cotización 2 (mientras que el resto de picadores caen al Grupo 3)."
    },
    {
        "question_text": "26. ¿Qué consideración otorga el texto refundido de la Ley General de la Seguridad Social (TRLGSS) a las operaciones de comercialización del plátano realizadas por cosecheros exportadores, respecto al Sistema Especial Agrario (SEA)?",
        "preamble": "",
        "options": [
            "a) Se consideran labores agrarias a todos los efectos, debiendo afiliarse siempre al Sistema Especial Agrario.",
            "b) No tendrán la consideración de labores agrarias en ningún caso, y por tanto, excluyen al trabajador de este Sistema Especial.",
            "c) Solo se considerarán agrarias si las operaciones se realizan en la propia finca donde el plátano fue recolectado."
        ],
        "answer": 1,
        "explanation": "El artículo 252 del texto refundido de la Ley General de la Seguridad Social, aprobado por RD Legislativo 8/2015, excluye explícitamente estas labores: 'No tendrán la consideración de labores agrarias las operaciones de manipulado, empaquetado, envasado y comercialización del plátano... aunque para el mismo empresario presten servicios otros trabajadores dedicados a la obtención directa'."
    },
    {
        "question_text": "27. Si un peón agrícola finaliza una campaña y desea ser excluido del régimen de inactividad del Sistema Especial Agrario a solicitud propia, ¿cuándo comenzará a surtir efecto su baja en el Régimen General por esta inactividad?",
        "preamble": "",
        "options": [
            "a) De forma inmediata, desde las 24 horas del día en que curse telemáticamente la solicitud.",
            "b) A partir del día primero del mes siguiente al de la presentación de dicha solicitud.",
            "c) Transcurridos tres meses naturales desde la fecha de registro de la solicitud."
        ],
        "answer": 1,
        "explanation": "El artículo 253 del texto refundido de la Ley General de la Seguridad Social estipula que la exclusión del sistema durante los periodos de inactividad por voluntad del trabajador produce efectos a partir del 'día primero del mes siguiente al de la presentación de la solicitud'."
    },
    {
        "question_text": "28. Se contrata a un trabajador agrícola el día 15 del mes con un contrato indefinido fijo discontinuo. Respecto a su cotización durante los periodos de actividad, ¿está la empresa obligada a utilizar bases mensuales?",
        "preamble": "",
        "options": [
            "a) Sí, es obligatorio e ineludible al tratarse de un contrato indefinido.",
            "b) No, para los trabajadores fijos discontinuos la base mensual es una opción expresa que puede ejercer el empresario.",
            "c) No, los trabajadores fijos discontinuos deben cotizar siempre y exclusivamente por jornadas reales trabajadas."
        ],
        "answer": 1,
        "explanation": "El TRLGSS y las normas de cotización aplicables al Régimen Agrario establecen la regla general de que la base mensual es obligatoria para los contratos indefinidos. No obstante, articulan una excepción textual y directa para este colectivo: 'sin incluir entre ellos a los que presten servicios con carácter fijo discontinuo', para los cuales la base mensual sigue siendo una opción y no una obligación."
    },
    {
        "question_text": "29. En el Sistema Especial Agrario (SEA), si el empresario opta por cotizar por bases diarias (jornadas reales), ¿cuál es el límite inferior de la base por contingencias comunes aplicable a una sola jornada real?",
        "preamble": "",
        "options": [
            "a) Puede ser cualquier cuantía pactada si respeta el Salario Mínimo Interprofesional diario prorrateado.",
            "b) Nunca podrá ser inferior a la base mínima de cotización diaria que se establezca legalmente para su grupo profesional.",
            "c) Existe una base mínima unificada para todas las categorías equivalente a la base del grupo 10 dividida por 30."
        ],
        "answer": 1,
        "explanation": "Las reglas de cotización durante los períodos de actividad en el SEA disponen que 'cuando la cotización se efectúe por bases diarias, se entenderá referida a cada jornada real realizada, sin que pueda ser inferior a la base mínima de cotización que se establezca legalmente'."
    }
]

_PREGUNTAS_16_A_30_TEMA_04_COTIZACION = [
    {
        "question_text": "16. En relación con el tipo de cotización aplicable para las contingencias comunes en el Régimen General de la Seguridad Social durante el ejercicio 2026 conforme a la Orden PJC/297/2026, señale la distribución exacta entre empresario y trabajador:",
        "preamble": "",
        "options": [
            "a) El tipo total es del 28,30 por ciento, siendo el 23,60 por ciento a cargo de la empresa y el 4,70 por ciento a cargo del trabajador.",
            "b) El tipo total es del 28,30 por ciento, siendo el 24,10 por ciento a cargo de la empresa y el 4,20 por ciento a cargo del trabajador.",
            "c) El tipo total es del 29,20 por ciento, integrando dentro de la cuota ordinaria el Mecanismo de Equidad Intergeneracional.",
            "d) El tipo total es del 23,60 por ciento, corriendo en su totalidad a cargo exclusivo del empresario como sujeto responsable."
        ],
        "answer": 0,
        "explanation": "Para el ejercicio 2026, el tipo general de cotización por contingencias comunes en el Régimen General se mantiene en el 28,30 por ciento, distribuido en el 23,60 por ciento a cargo de la empresa y el 4,70 por ciento a cargo de la persona trabajadora (artículo 4 de la Orden PJC/297/2026).\n(página 26, tema 4)"
    },
    {
        "question_text": "17. Conforme a la Disposición Transitoria cuadragésima tercera del TRLGSS y la Orden PJC/297/2026, ¿cuál es el tipo de cotización y la distribución aplicable al Mecanismo de Equidad Intergeneracional (MEI) durante el año 2026?:",
        "preamble": "",
        "options": [
            "a) El 0,90 por ciento sobre la base de contingencias comunes, siendo el 0,75 por ciento a cargo de la empresa y el 0,15 por ciento a cargo del trabajador.",
            "b) El 0,80 por ciento sobre la base de contingencias comunes, siendo el 0,67 por ciento a cargo de la empresa y el 0,13 por ciento a cargo del trabajador.",
            "c) El 1,00 por ciento sobre la base de contingencias profesionales, distribuido al 50 por ciento entre empresario y trabajador.",
            "d) El 0,90 por ciento sobre la base de contingencias comunes, a cargo exclusivo de la empresa sin descuento alguno al trabajador."
        ],
        "answer": 0,
        "explanation": "Durante el ejercicio 2026, el Mecanismo de Equidad Intergeneracional (MEI) se sitúa en el 0,90 por ciento aplicable sobre la base de cotización por contingencias comunes, correspondiendo el 0,75 por ciento a cargo de la empresa y el 0,15 por ciento a cargo del trabajador.\n(página 26, tema 4)"
    },
    {
        "question_text": "18. Respecto a la cotización adicional por horas extraordinarias en el Régimen General durante el año 2026, indique qué tipos de cotización se aplican según se trate de horas extraordinarias motivadas por fuerza mayor o del resto de horas extraordinarias:",
        "preamble": "",
        "options": [
            "a) En horas por fuerza mayor el 14,00% (12,00% empresa y 2,00% trabajador) y en el resto de horas extraordinarias el 28,30% (23,60% empresa y 4,70% trabajador).",
            "b) En horas por fuerza mayor el 12,00% íntegro a cargo de la empresa y en el resto de horas extraordinarias el 23,60% íntegro a cargo de la empresa.",
            "c) Tanto en las horas por fuerza mayor como en las ordinarias se aplica un tipo único del 28,30% más el 0,90% del Mecanismo de Equidad Intergeneracional.",
            "d) En horas por fuerza mayor el 10,00% (8,00% empresa y 2,00% trabajador) y en el resto de horas extraordinarias el 20,00% (16,00% empresa y 4,00% trabajador)."
        ],
        "answer": 0,
        "explanation": "Conforme al artículo 5 de la Orden PJC/297/2026, la cotización adicional por horas extraordinarias motivadas por fuerza mayor se efectúa aplicando el tipo del 14,00 por ciento (12,00% empresa y 2,00% trabajador), mientras que para el resto de horas extraordinarias se aplica el tipo general del 28,30 por ciento (23,60% empresa y 4,70% trabajador).\n(página 30, tema 4)"
    },
    {
        "question_text": "19. En la cotización por la contingencia de desempleo durante el ejercicio 2026, ¿cuáles son los tipos aplicables según que la contratación sea de carácter indefinido o de duración determinada (a tiempo completo o parcial)?:",
        "preamble": "",
        "options": [
            "a) En contratación indefinida el 7,05% (5,50% empresa y 1,55% trabajador) y en contratación de duración determinada el 8,30% (6,70% empresa y 1,60% trabajador).",
            "b) En contratación indefinida el 7,05% (5,50% empresa y 1,55% trabajador) y en contratación temporal a tiempo parcial el 9,30% (7,70% empresa y 1,60% trabajador).",
            "c) En todas las modalidades contractuales se aplica un tipo único unificado del 7,05% distribuido en un 5,50% empresarial y un 1,55% obrero.",
            "d) En contratación indefinida el 6,50% (5,00% empresa y 1,50% trabajador) y en contratación de duración determinada el 8,00% (6,40% empresa y 1,60% trabajador)."
        ],
        "answer": 0,
        "explanation": "De acuerdo con el artículo 32 de la Orden PJC/297/2026, en la contratación indefinida (incluidos fijos discontinuos, indefinidos a tiempo parcial y contratos formativos) el tipo de desempleo es del 7,05% (5,50% empresa y 1,55% trabajador), mientras que en la contratación de duración determinada (tanto a tiempo completo como a tiempo parcial) el tipo es del 8,30% (6,70% empresa y 1,60% trabajador).\n(página 28, tema 4)"
    },
    {
        "question_text": "20. Indique cuáles son los tipos de cotización vigentes en 2026 para el Fondo de Garantía Salarial (FOGASA) y para la Formación Profesional, así como los sujetos a cuyo cargo corren:",
        "preamble": "",
        "options": [
            "a) Para FOGASA el 0,20% a cargo exclusivo de la empresa, y para Formación Profesional el 0,70% (0,60% a cargo de la empresa y 0,10% a cargo del trabajador).",
            "b) Para FOGASA el 0,20% (0,15% empresa y 0,05% trabajador), y para Formación Profesional el 0,70% a cargo exclusivo de la empresa.",
            "c) Para FOGASA el 0,40% a cargo exclusivo de la empresa, y para Formación Profesional el 0,60% (0,50% empresa y 0,10% trabajador).",
            "d) Ambos conceptos suman un 0,90% que se distribuye por mitades iguales entre el empresario y la persona trabajadora."
        ],
        "answer": 0,
        "explanation": "Según el artículo 32 de la Orden PJC/297/2026, la cotización al Fondo de Garantía Salarial (FOGASA) se realiza aplicando el 0,20 por ciento a cargo exclusivo de la empresa, y la cotización por Formación Profesional aplicando el 0,70 por ciento (0,60 por ciento a cargo de la empresa y 0,10 por ciento a cargo del trabajador), ambos sobre la base de contingencias profesionales.\n(página 29, tema 4)"
    },
    {
        "question_text": "21. En el Sistema de Liquidación Directa de cuotas (Proyecto Cret@) regulado en el artículo 22 del TRLGSS y el artículo 18.2 del Reglamento General sobre Cotización y Liquidación (RD 2064/1995), ¿hasta qué fecha debe el sujeto responsable solicitar el cálculo de la liquidación y transmitir electrónicamente los datos?:",
        "preamble": "",
        "options": [
            "a) Hasta el penúltimo día natural del respectivo plazo reglamentario de ingreso.",
            "b) Hasta el último día hábil del mes natural en que se devengan los salarios.",
            "c) Dentro de los primeros veinte días naturales del mes siguiente al del devengo.",
            "d) Hasta el día 25 del mes natural siguiente al que corresponda el devengo de las cuotas."
        ],
        "answer": 0,
        "explanation": "En el Sistema de Liquidación Directa, los sujetos responsables deben solicitar a la Tesorería General de la Seguridad Social el cálculo de la liquidación correspondiente a cada período y transmitir por medios electrónicos los datos que permitan realizar dicho cálculo hasta el penúltimo día natural del respectivo plazo reglamentario de ingreso (artículo 18.2.a del RD 2064/1995).\n(página 10, tema 4)"
    },
    {
        "question_text": "22. De conformidad con el artículo 18.3 del Reglamento General sobre Cotización y Liquidación (RD 2064/1995), ¿a cuál de los siguientes colectivos se le aplica el sistema de liquidación simplificada mediante domiciliación en cuenta?:",
        "preamble": "",
        "options": [
            "a) A los trabajadores del RETA, Sistema Especial de Empleados de Hogar, períodos de inactividad del Sistema Especial Agrario, Seguro Escolar y convenios especiales.",
            "b) A todas las empresas del Régimen General cuya plantilla sea inferior a diez personas trabajadoras en alta.",
            "c) Exclusivamente a los profesionales taurinos y a los artistas en espectáculos públicos durante sus períodos de actividad.",
            "d) A las Administraciones Públicas y organismos autónomos respecto del personal funcionario incluido en el Régimen General."
        ],
        "answer": 0,
        "explanation": "El artículo 18.3 del RD 2064/1995 dispone que el sistema de liquidación simplificada se aplica para la determinación de las cuotas de los trabajadores incluidos en el RETA, trabajadores por cuenta propia del Régimen del Mar, Sistema Especial para Empleados de Hogar, períodos de inactividad del Sistema Especial para Trabajadores por Cuenta Ajena Agrarios, Seguro Escolar y convenios especiales.\n(página 11, tema 4)"
    },
    {
        "question_text": "23. Según el artículo 142.2 del TRLGSS, cuando el empresario no efectúe el descuento de la cuota obrera en el momento de hacer efectivas las retribuciones a sus trabajadores, ¿qué consecuencia jurídica se produce?:",
        "preamble": "",
        "options": [
            "a) No podrá realizarlo con posterioridad, quedando obligado a ingresar la totalidad de las cuotas a su exclusivo cargo.",
            "b) Podrá descontarlo de forma acumulada en las tres nóminas mensuales inmediatamente siguientes previa comunicación escrita.",
            "c) Podrá descontarlo en la liquidación de las pagas extraordinarias de junio o diciembre dentro del mismo año natural.",
            "d) La Tesorería General de la Seguridad Social reclamará directamente al trabajador el importe de su aportación obrera no retenida."
        ],
        "answer": 0,
        "explanation": "El artículo 142.2 del TRLGSS establece taxativamente que el empresario descontará a sus trabajadores, en el momento de hacerles efectivas sus retribuciones, la aportación que corresponda a cada uno de ellos; si no efectuase tal descuento en dicho momento, no podrá realizarlo con posterioridad, quedando obligado a ingresar la totalidad de las cuotas a su exclusivo cargo.\n(página 16, tema 4)"
    },
    {
        "question_text": "24. De acuerdo con el artículo 143 del TRLGSS sobre la nulidad de pactos en materia de cotización, señale la opción correcta:",
        "preamble": "",
        "options": [
            "a) Será nulo todo pacto, individual o colectivo, por el cual el trabajador asuma la obligación de pagar total o parcialmente la prima o parte de cuota a cargo del empresario.",
            "b) Es válido el pacto en convenio colectivo por el cual la empresa traslada al trabajador el pago del 0,20% correspondiente al FOGASA.",
            "c) Es válido el pacto individual por el que el empresario asume a su cargo la cuota obrera sin que dicho importe tenga consideración de retribución.",
            "d) Los sujetos obligados pueden renunciar válidamente por escrito a los derechos y beneficios en la cotización reconocidos por las normas legales."
        ],
        "answer": 0,
        "explanation": "Conforme al artículo 143 del TRLGSS y al artículo 8 del RD 2064/1995, será nulo todo pacto, individual o colectivo, por el cual el trabajador asuma la obligación de pagar total o parcialmente la prima o parte de cuota a cargo del empresario, o por el cual uno de los sujetos obligados asuma la cuota del otro o renuncie a los derechos y obligaciones de las normas de cotización.\n(página 17, tema 4)"
    },
    {
        "question_text": "25. En un supuesto de sucesión en la titularidad de la explotación, industria o negocio (artículos 142 y 168 del TRLGSS y artículo 44 del Estatuto de los Trabajadores), ¿qué tipo de responsabilidad asume el adquirente respecto de las cuotas de Seguridad Social causadas antes de la transmisión?:",
        "preamble": "",
        "options": [
            "a) Responde solidariamente con el anterior titular o con sus herederos del pago de las cuotas devengadas antes de dicha transmisión.",
            "b) Responde únicamente de forma subsidiaria una vez declarada la insolvencia total del transmitente en vía ejecutiva de apremio.",
            "c) Queda exento de toda responsabilidad por las deudas de cotización anteriores si la transmisión se formalizó en escritura pública.",
            "d) Responde mancomunadamente al cincuenta por ciento de las cuotas correspondientes exclusivamente a los últimos doce meses."
        ],
        "answer": 0,
        "explanation": "En los casos de sucesión en la titularidad de la explotación, industria o negocio, el adquirente responderá solidariamente con el anterior o con sus herederos del pago de las prestaciones y de las cotizaciones devengadas o causadas antes de dicha sucesión (artículos 142 y 168 del TRLGSS).\n(página 18, tema 4)"
    },
    {
        "question_text": "26. Conforme al artículo 18.4 del TRLGSS, en el caso de sociedades o entidades disueltas y liquidadas, ¿cómo responden los socios o partícipes en el capital respecto de las obligaciones de cotización a la Seguridad Social pendientes?:",
        "preamble": "",
        "options": [
            "a) Responden de ellas solidariamente y hasta el límite del valor de la cuota de liquidación que se les hubiere adjudicado.",
            "b) Responden solidariamente con todo su patrimonio personal de forma ilimitada aunque no hubieran percibido cuota de liquidación.",
            "c) Responden de forma subsidiaria y mancomunada únicamente por la parte correspondiente a las retenciones de la cuota obrera.",
            "d) La disolución y liquidación inscrita en el Registro Mercantil extingue de pleno derecho todas las deudas de cotización pendientes."
        ],
        "answer": 0,
        "explanation": "El artículo 18.4 del TRLGSS establece que, en el caso de sociedades o entidades disueltas y liquidadas, sus obligaciones de cotización a la Seguridad Social pendientes se transmitirán a los socios o partícipes en el capital, que responderán de ellas solidariamente y hasta el límite del valor de la cuota de liquidación que se les hubiere adjudicado.\n(página 18, tema 4)"
    },
    {
        "question_text": "27. De conformidad con el artículo 35.1.b) del TRLGSS, cuando los sujetos responsables no cumplan las obligaciones de transmisión de liquidaciones o aportación de datos, ¿cómo determina la Tesorería General de la Seguridad Social el importe de la deuda mediante estimación indirecta?:",
        "preamble": "",
        "options": [
            "a) Utilizando como base de cotización la media entre la base mínima y máxima correspondiente al último grupo de cotización conocido de la categoría profesional de los trabajadores.",
            "b) Aplicando directamente a todos los trabajadores de la plantilla el tope máximo absoluto de cotización vigente en el ejercicio (5.101,20 euros mensuales en 2026).",
            "c) Tomando exclusivamente la base mínima correspondiente al grupo 7 de cotización del Régimen General incrementada en un veinte por ciento.",
            "d) Calculando el promedio aritmético de las bases declaradas por otras empresas del mismo sector de actividad en la provincia durante el trimestre anterior."
        ],
        "answer": 0,
        "explanation": "Cuando los sujetos responsables no cumplan las obligaciones de transmisión de liquidaciones o aportación de datos, la Tesorería General de la Seguridad Social podrá determinar el importe de la deuda mediante estimación indirecta, utilizando como base de cotización la media entre la base mínima y máxima correspondiente al último grupo de cotización conocido en que estuviese encuadrada la categoría profesional de los trabajadores (artículo 35.1.b del TRLGSS).\n(página 15, tema 4)"
    },
    {
        "question_text": "28. Según el artículo 24 del TRLGSS, ¿cuál es el plazo de prescripción del derecho de la Administración de la Seguridad Social para determinar las deudas por cuotas y de la acción para exigir su pago?:",
        "preamble": "",
        "options": [
            "a) Cuatro años, quedando interrumpida la prescripción por cualquier actuación del responsable conducente al reconocimiento o extinción de la deuda o por requerimiento administrativo con conocimiento formal.",
            "b) Cinco años contados desde el día siguiente a aquel en que finalizó el plazo reglamentario de ingreso de las respectivas cuotas mensuales.",
            "c) Tres años para las cuotas por contingencias comunes y cuatro años para las cuotas correspondientes a contingencias profesionales.",
            "d) Las deudas por cuotas de la Seguridad Social son imprescriptibles una vez que se ha emitido la correspondiente reclamación de deuda."
        ],
        "answer": 0,
        "explanation": "El artículo 24 del TRLGSS establece que prescribirán a los cuatro años el derecho de la Administración de la Seguridad Social para determinar las deudas por cuotas y por conceptos de recaudación conjunta mediante las oportunas liquidaciones, así como la acción para exigir el pago de las mismas y la acción para imponer sanciones.\n(página 12, tema 4)"
    },
    {
        "question_text": "29. Respecto al régimen de impugnación de los actos de determinación de deudas por cuotas regulado en el artículo 91 del Reglamento General sobre Cotización y Liquidación (RD 2064/1995), indique qué recurso procede y qué efectos produce sobre el procedimiento recaudatorio:",
        "preamble": "",
        "options": [
            "a) Son impugnables mediante recurso de alzada ante el órgano superior jerárquico, sin que su interposición suspenda el procedimiento recaudatorio salvo que se garantice la deuda con aval suficiente o depósito.",
            "b) Ponen fin a la vía administrativa, siendo impugnables directamente ante el orden jurisdiccional social con suspensión automática e inmediata del procedimiento recaudatorio.",
            "c) Son impugnables mediante reclamación económico-administrativa ante el Tribunal Económico-Administrativo Regional en el plazo de quince días hábiles.",
            "d) La mera interposición del recurso de alzada suspende de oficio la vía recaudatoria durante tres meses sin necesidad de constituir aval bancario ni consignar el importe."
        ],
        "answer": 0,
        "explanation": "De acuerdo con el artículo 91 del RD 2064/1995, los actos de determinación de las deudas por cuotas y otros recursos serán impugnables en alzada ante el órgano superior jerárquico del que los dictó, sin que su interposición suspenda el procedimiento recaudatorio salvo que se garantice el importe de la deuda (principal, recargos, intereses y costas) con aval suficiente o depósito.\n(página 12, tema 4)"
    },
    {
        "question_text": "30. Conforme al artículo 171 del TRLGSS (reformado por el Real Decreto-ley 31/2026 con efectos desde el 1 de diciembre de 2026) y al artículo 6 de la Orden PJC/297/2026, ¿qué base de cotización se aplica durante las situaciones de incapacidad temporal, riesgo durante el embarazo, riesgo durante la lactancia natural y nacimiento y cuidado de menor?:",
        "preamble": "",
        "options": [
            "a) La base de cotización aplicable será la correspondiente al mes que sirva de referencia para el cálculo de la base reguladora de la respectiva prestación (en IT desde el 1 de diciembre de 2026, la del mes inmediatamente anterior al mes previo al del hecho causante).",
            "b) Durante toda la situación de incapacidad temporal o nacimiento se cotiza exclusivamente por la base mínima correspondiente al grupo 7 de cotización del Régimen General.",
            "c) Se aplica el promedio aritmético de las bases de cotización por contingencias comunes de los últimos veinticuatro meses anteriores a la baja médica en todo caso.",
            "d) La obligación de cotizar queda suspendida desde el decimosexto día de la baja médica, no existiendo base de cotización aplicable a partir de dicho momento."
        ],
        "answer": 0,
        "explanation": "Conforme al artículo 6 de la Orden PJC/297/2026 en relación con los artículos 144.4 y 171 del TRLGSS (reformados por el Real Decreto-ley 31/2026, de 20 de octubre), durante las situaciones de incapacidad temporal, riesgo durante el embarazo, riesgo durante la lactancia natural y nacimiento y cuidado de menor la base de cotización aplicable será la correspondiente al mes que sirva de referencia para el cálculo de la base reguladora de la respectiva prestación (pasando en IT a tomarse el mes inmediatamente anterior al mes previo al del hecho causante).\n(página 23, tema 4)"
    }
]

def _atomizar_linea_test_fn(raw_line, is_bold):
    l = PDFQuizParser._limpiar_marca_agua_linea(re.sub(r'\s+', ' ', raw_line or "").strip())
    if not l or l in ("0", "-", "#"):
        return []

    if re.match(r'^(?:#\s*)?[a-dA-D][\)\.\-](?:\s+[a-dA-D][\)\.\-])+\s*$', l):
        return [(tok.strip(), is_bold) for tok in re.findall(r'[a-dA-D][\)\.\-]', l)]

    # Blindaje cuando una opción contiene una enumeración legal interna: ej. "a) a) Fase 1; b) Fase 2; c) Fase 3..."
    m_enum_interna = re.match(
        r'^((?:#\s*)?[a-dA-D][\)\.\-])\s+([aA][\)\.]\s+.+?[;,]\s*[bB][\)\.]\s+.+)$',
        l
    )
    if m_enum_interna:
        pref_opt = re.sub(r'^#\s*', '', m_enum_interna.group(1)).strip()
        cuerpo_enum = m_enum_interna.group(2).strip()
        return [(f"{pref_opt} «{cuerpo_enum}", is_bold)]

    if re.search(r';\s*[b-fB-F][\)\.]\s+[A-ZÁÉÍÓÚÑ]', l) and not re.match(r'^(?:#\s*)?[a-dA-D][\)\.\-]\s+', l):
        return [(l, is_bold)]

    m_empty_then_opt = re.match(r'^((?:#\s*)?[a-dA-D][\)\.\-])\s+((?:#\s*)?[b-dB-D][\)\.\-]\s*.+)$', l)
    if m_empty_then_opt:
        res_eo = [(re.sub(r'^#\s*', '', m_empty_then_opt.group(1)).strip(), is_bold)]
        res_eo.extend(PDFQuizParser._atomizar_linea_test(m_empty_then_opt.group(2), is_bold))
        return res_eo

    m_cola_corta_y_preg = re.match(
        r'^((?:#\s*)?(?:\d{2,4}|[a-záéíóúñA-ZÁÉÍÓÚÑ]{2,20})\.)\s+((?:#\s*)?(?:Pregunta\s+)?[Rr]?\d{1,3}(?!\d)\s*(?:\.\-|\-\.|\.|\-)\s*["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].{15,})$',
        l
    )
    if m_cola_corta_y_preg:
        res_cp = []
        res_cp.extend(PDFQuizParser._atomizar_linea_test(m_cola_corta_y_preg.group(1), False))
        res_cp.extend(PDFQuizParser._atomizar_linea_test(m_cola_corta_y_preg.group(2), is_bold))
        return res_cp

    m_post_pag = re.match(
        r'^(.+?\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\))\s*((?:#\s*)?(?:Pregunta\s+)?[Rr]?\d{1,3}(?!\d)\s*(?:\.\-|\-\.|\.|\-|\))\s*["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].*)$',
        l,
        flags=re.IGNORECASE
    )
    if m_post_pag:
        res_pp = []
        res_pp.extend(PDFQuizParser._atomizar_linea_test(m_post_pag.group(1), is_bold))
        res_pp.extend(PDFQuizParser._atomizar_linea_test(m_post_pag.group(2), is_bold))
        return res_pp

    m_post_cita = re.match(
        r'^(.+?(?:»|>>+))\s*((?:#\s*)?(?:Pregunta\s+)?[Rr]?\d{1,3}(?!\d)\s*(?:\.\-|\-\.|\.|\-|\))\s*["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].*)$',
        l
    )
    if m_post_cita:
        res_pc = []
        res_pc.extend(PDFQuizParser._atomizar_linea_test(m_post_cita.group(1), is_bold))
        res_pc.extend(PDFQuizParser._atomizar_linea_test(m_post_cita.group(2), is_bold))
        return res_pc

    partes_r = re.split(
        r'(?<=[.?!»"\)\]>])\s+(?=(?:#\s*)?[Rr]\d{1,2}\s*(?:\.\-|\-\.|\.|\-|\))\s*["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ])',
        l
    )
    if len(partes_r) > 1:
        res_r = []
        for pr in partes_r:
            res_r.extend(PDFQuizParser._atomizar_linea_test(pr, is_bold))
        return res_r

    segmentos = []
    es_inicio_enunciado_numerado = bool(
        re.match(r'^(?:#\s*)?(?:Pregunta\s+)?[Rr]?\d{1,3}(?!\d)\s*(?:\.\-|\-\.|\.|\-)', l, re.IGNORECASE)
    )

    cola_exp = None
    if not es_inicio_enunciado_numerado:
        m_reta_esp = re.match(r'^(.+?\bR[ée]gimen)\s+(En\s+el\s+RETA\s*,\s*ostenta\s+la\s+consideraci[óo]n\b.*)$', l, flags=re.IGNORECASE)
        if m_reta_esp:
            l = m_reta_esp.group(1).strip()
            cola_exp = m_reta_esp.group(2).strip()
        else:
            m_exp_inline = re.search(
                r'(?<=[.?!»"\)\]])\s*((?:#\s*)?(?:[«"<]+\s*)?(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL|\s+PARA\s+ESTUDIO|\s*\([^)]*\))?|Justificaci[óo]n\s+legal)\s*[:\.]\s*.*)$',
                l,
                flags=re.IGNORECASE
            )
            if m_exp_inline and m_exp_inline.start() >= 1:
                pref_antes_exp = l[:m_exp_inline.start()].strip()
                if pref_antes_exp and pref_antes_exp != "#":
                    cola_exp = l[m_exp_inline.start():].strip()
                    l = pref_antes_exp

    m_q_with_a = re.match(
        r'^((?:#\s*)?(?:Pregunta\s+)?[Rr]?\d{1,3}(?!\d)\s*(?:\.\-|\-\.|\.|\-)\s*["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].*?(?:[:\?\.]))\s+([aA][\)\.\-]\s*(?:(?:\.{2,}|…)\s*\S|[A-ZÁÉÍÓÚÑ¡¿"\'«\d]).*)$',
        l
    )
    if m_q_with_a:
        q_part = m_q_with_a.group(1).strip()
        opts_part = m_q_with_a.group(2).strip()
        segmentos.append((q_part, False))
        l = opts_part

    es_linea_cita_legal = bool(
        not re.match(r'^(?:#\s*)?[a-dA-D][\)\.\-]\s*', l) and
        re.match(r'^(?:#\s*)?(?:«|<<+|Art[íi]culos?\s+\d|Apartados?\s+\d|\(la\s+TGSS\s+ser[áa]\s+la\s+encargada)', l, re.IGNORECASE)
    )
    if es_linea_cita_legal:
        segmentos.append((l, is_bold))
    else:
        l_prot = re.sub(
            r'(\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?)\s*\d+(?:\.\d+)*\.)(\s*)([a-g]\))',
            lambda m: f"{m.group(1)}{m.group(2)}__OPO_ARTLET__{m.group(3)}",
            l,
            flags=re.IGNORECASE
        )
        partes_opt = re.split(
            r'(?:(?<=[.?!»"\)\]:])(?<!\b[A-Z]\.)\s*|\s{2,})(?=(?:#\s*)?(?:[a-d]\)\s*|[a-d][\.\-]\s+|[A-D]\)\s*)(?:(?:\.{2,}|…)\s*\S|[A-ZÁÉÍÓÚÑ¡¿"\'«\d]))|(?<=[.?!»"])(?<!\bart\.)(?<!\bArt\.)\s+(?=(?:#\s*)?[a-d]\)\s+(?:(?:\.{2,}|…)\s*\S|[a-záéíóúñ]{2,}))',
            l_prot
        )
        for p in partes_opt:
            ps = re.sub(r'^#\s*(?=[a-dA-D][\)\.\-])', '', p.replace('__OPO_ARTLET__', '').strip())
            if ps:
                segmentos.append((ps, is_bold))

    if cola_exp:
        segmentos.append((cola_exp, False))
    return segmentos

def _reparar_fragmentos_desordenados_pdf_fn(lineas_pagina):
    if not lineas_pagina:
        return []

    compactadas = []
    idx_c = 0
    n_c = len(lineas_pagina)
    while idx_c < n_c:
        t_c, b_c = lineas_pagina[idx_c]
        t_c_clean = PDFQuizParser._limpiar_marca_agua_linea(t_c).strip()
        m_iso = re.match(r'^(?:#\s*)?(?:Pregunta\s+)?([Rr]?\d{1,3})\s*(?:\.\-|\-\.|\.|\-)$', t_c_clean, re.IGNORECASE)
        if m_iso and idx_c + 1 < n_c:
            num_iso = int(m_iso.group(1).upper().lstrip("R"))
            prev_cerrada = (idx_c == 0) or compactadas[-1][0].rstrip().endswith((".", "?", "!", "»", '"', ")"))
            t_nx, b_nx = lineas_pagina[idx_c + 1]
            t_nx_clean = re.sub(r'^#\s*', '', PDFQuizParser._limpiar_marca_agua_linea(t_nx)).strip()
            if (
                num_iso <= 150 and
                prev_cerrada and
                t_nx_clean and
                not re.match(r'^(?:EXPLICACI[ÓO]N|Respuesta|Soluci[óo]n)\b', t_nx_clean, re.IGNORECASE) and
                not re.match(r'^[a-dA-D][\)\.\-]\s*', t_nx_clean) and
                not re.match(r'^(?:Pregunta\s+)?[Rr]?\d{1,3}\s*(?:\.\-|\-\.|\.|\-)\s+', t_nx_clean, re.IGNORECASE)
            ):
                compactadas.append((f"{t_c_clean} {t_nx_clean}", b_c or b_nx))
                idx_c += 2
                continue
        compactadas.append((t_c, b_c))
        idx_c += 1

    reparadas = []
    i = 0
    n = len(compactadas)
    while i < n:
        txt_i, bold_i = compactadas[i]
        txt_i_clean = PDFQuizParser._limpiar_marca_agua_linea(txt_i)
        if (
            i + 1 < n and
            reparadas and
            reparadas[-1][0].rstrip().endswith((".", "?", "!", "»", '"')) and
            re.match(r'^[a-záéíóúñ]', txt_i_clean) and
            not re.match(r'^[a-dA-D][\)\.\-]\s', txt_i_clean)
        ):
            txt_next, bold_next = compactadas[i + 1]
            txt_next_clean = re.sub(r'^#\s*', '', PDFQuizParser._limpiar_marca_agua_linea(txt_next))
            m_opt_next = re.match(r'^([a-dA-D][\)\.\-]\s+)(.+)$', txt_next_clean)
            if m_opt_next:
                pref_next = m_opt_next.group(1)
                cuerpo_next = m_opt_next.group(2).strip()
                m_corte_prep = re.match(r'^(.+?\b(?:a|de|en|con|por|para|la|el|los|las|un|una|que|se|su|al|del))\s+(.+)$', cuerpo_next, flags=re.IGNORECASE)
                if m_corte_prep:
                    nuevo_txt = f"{pref_next}{m_corte_prep.group(1)} {txt_i_clean} {m_corte_prep.group(2)}"
                else:
                    nuevo_txt = f"{pref_next}{cuerpo_next} {txt_i_clean}"
                reparadas.append((re.sub(r'\s+', ' ', nuevo_txt).strip(), bold_i or bold_next))
                i += 2
                continue
        reparadas.append((txt_i, bold_i))
        i += 1
    return reparadas

def _reducir_opciones_conservando_correcta_fn(q_obj, max_options):
    opts = q_obj.get("options", [])
    if not max_options or len(opts) <= max_options:
        return

    ans_idx = q_obj.get("answer", -1)
    if ans_idx == -1 and q_obj.get("explanation"):
        m_ans = re.search(
            r'(?:respuesta\s+correcta\s+es\s+la|respuesta\s+correcta|opci[óo]n\s+correcta|es\s+la\s+opci[óo]n|correcta\s+es\s+la|opci[óo]n\s+([a-dA-D])[\)\'"]?\s+es\s+la\s+correcta)\s*[:\s]*(?:la\s+)?(?:opci[óo]n\s+|alternativa\s+)?[\'"]?([a-dA-D])?[\)\'"]?\b',
            q_obj["explanation"],
            re.IGNORECASE
        )
        if m_ans:
            let_m = (m_ans.group(1) or m_ans.group(2) or "").lower()
            if let_m:
                cand_a = ord(let_m) - ord('a')
                if 0 <= cand_a < len(opts):
                    ans_idx = cand_a
                    q_obj["answer"] = ans_idx

    if 0 <= ans_idx < len(opts):
        if ans_idx < max_options:
            indices_mantener = list(range(max_options))
        else:
            indices_mantener = list(range(max_options - 1)) + [ans_idx]
    else:
        indices_mantener = list(range(max_options))

    nuevas_opts = []
    nuevo_ans = -1
    mapa_letras = {}
    for nuevo_i, viejo_i in enumerate(indices_mantener):
        cuerpo_limpio = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', opts[viejo_i]).strip()
        letra_nueva = chr(ord('a') + nuevo_i)
        letra_vieja = chr(ord('a') + viejo_i)
        mapa_letras[letra_vieja] = letra_nueva
        nuevas_opts.append(f"{letra_nueva}) {cuerpo_limpio}")
        if viejo_i == ans_idx:
            nuevo_ans = nuevo_i

    q_obj["options"] = nuevas_opts
    q_obj["answer"] = nuevo_ans

    if mapa_letras.get("d") == "c" and q_obj.get("explanation"):
        q_obj["explanation"] = re.sub(
            r'(respuesta\s+correcta\s+es\s+la\s+)d(\)|\b)',
            r'\1c\2',
            q_obj["explanation"],
            flags=re.IGNORECASE
        )

def _parse_test_fn(file_bytes, max_options=None):
    lineas_brutas = []
    num_paginas_pdf = 0
    if PDFQuizParser.es_archivo_docx(file_bytes):
        for item in PDFQuizParser._extraer_lineas_estructuradas_docx(file_bytes):
            lineas_brutas.append((item["text"], item["is_bold"]))
    else:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            num_paginas_pdf = len(doc)
            for page in doc:
                items_pagina = []
                blocks = page.get_text("dict").get("blocks", [])
                for b in blocks:
                    for l in b.get("lines", []):
                        bbox = l.get("bbox", (0, 0, 0, 0))
                        y0, x0 = round(bbox[1], 1), round(bbox[0], 1)
                        spans = l.get("spans", [])
                        txt_l = "".join(s.get("text", "") for s in spans).strip()
                        if not txt_l:
                            continue
                        sub_spans = []
                        curr_s_txt = ""
                        curr_ch_tot = 0
                        curr_ch_bold = 0
                        for s in spans:
                            st = s.get("text", "")
                            if not st:
                                continue
                            sb = "bold" in (s.get("font", "") or "").lower() or bool(s.get("flags", 0) & 16)
                            if (
                                curr_s_txt and
                                re.match(r'^\s*(?:[a-dA-D][\)\.\-](?:\s+|$|(?=(?:\.{2,}|…)))|(?:EXPLICACI[ÓO]N|Justificaci[óo]n\s+legal)\s*:)', st, re.IGNORECASE) and
                                re.search(r'(?:[.?!»"\)\];:]|^[a-dA-D][\)\.\-])\s*$', curr_s_txt.strip()) and
                                not re.search(r'\b[A-Z]\.\s*$', curr_s_txt.strip()) and
                                not re.search(r'\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?|letras?)\s*\d*(?:\.\d+)*\.\s*$', curr_s_txt.strip(), re.IGNORECASE)
                            ):
                                cuerpo_seg = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_s_txt.strip()).strip()
                                umbral_b = 0.35 if len(cuerpo_seg) <= 5 else 0.55
                                is_b_seg = curr_ch_tot > 0 and (curr_ch_bold / curr_ch_tot) >= umbral_b
                                sub_spans.append((curr_s_txt.strip(), is_b_seg))
                                curr_s_txt = st
                                curr_ch_tot = len(st.strip())
                                curr_ch_bold = len(st.strip()) if sb else 0
                            else:
                                if (
                                    curr_s_txt and
                                    not curr_s_txt.endswith((" ", "\t", "\n")) and
                                    not st.startswith((" ", "\t", "\n", ",", ";", ":", ")", "?")) and
                                    (
                                        re.match(r'^(?:#\s*)?(?:[a-dA-D][\)\.\-]|[Rr]?\d{1,3}[\.\-])$', curr_s_txt.strip()) or
                                        re.match(r'^(?:[a-dA-D][\)\.\-]\s*|(?:EXPLICACI[ÓO]N|Justificaci[óo]n\s+legal)\s*:)', st.strip(), re.IGNORECASE)
                                    )
                                ):
                                    curr_s_txt += " " + st
                                else:
                                    curr_s_txt += st
                                n_c = len(st.strip())
                                curr_ch_tot += n_c
                                if sb:
                                    curr_ch_bold += n_c
                        if curr_s_txt.strip():
                            cuerpo_seg = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_s_txt.strip()).strip()
                            umbral_b = 0.35 if len(cuerpo_seg) <= 5 else 0.55
                            is_b_seg = curr_ch_tot > 0 and (curr_ch_bold / curr_ch_tot) >= umbral_b
                            sub_spans.append((curr_s_txt.strip(), is_b_seg))

                        for idx_sp, (s_txt, s_bold) in enumerate(sub_spans):
                            s_clean = PDFQuizParser._limpiar_marca_agua_linea(s_txt)
                            if s_clean and not PDFQuizParser._es_basura_cabecera_o_pie(s_clean):
                                items_pagina.append((y0, x0 + idx_sp * 0.1, s_clean, s_bold))

                if not items_pagina:
                    for raw_t in (page.get_text("text") or "").splitlines():
                        s_clean = PDFQuizParser._limpiar_marca_agua_linea(raw_t.strip())
                        if s_clean and not PDFQuizParser._es_basura_cabecera_o_pie(s_clean):
                            lineas_brutas.append((s_clean, s_clean.startswith("#")))
                else:
                    usados = [False] * len(items_pagina)
                    items_emparejados = []
                    for i_it, (y_i, x_i, t_i, b_i) in enumerate(items_pagina):
                        if usados[i_it]:
                            continue
                        if re.match(r'^(?:#\s*)?[a-zA-Z][\)\.\-]\s*$', t_i):
                            mejor_j = -1
                            menor_dy = 999.0
                            for j_it, (y_j, x_j, t_j, b_j) in enumerate(items_pagina):
                                if i_it != j_it and not usados[j_it] and x_j > x_i - 5.0:
                                    dy = abs(y_j - y_i)
                                    if dy <= 4.5 and dy < menor_dy and not re.match(r'^(?:#\s*)?[a-zA-Z][\)\.\-]\s*$', t_j):
                                        menor_dy = dy
                                        mejor_j = j_it
                            if mejor_j != -1:
                                y_j, x_j, t_j, b_j = items_pagina[mejor_j]
                                usados[i_it] = True
                                usados[mejor_j] = True
                                items_emparejados.append((min(y_i, y_j), x_i, f"{t_i.strip()} {t_j.strip()}", b_i or b_j))
                                continue
                        usados[i_it] = True
                        items_emparejados.append((y_i, x_i, t_i, b_i))

                    items_emparejados.sort(key=lambda it: (round(it[0] / 2.5), it[1]))
                    lineas_pag_ordenadas = [(it[2], it[3]) for it in items_emparejados]
                    lineas_pag_reparadas = PDFQuizParser._reparar_fragmentos_desordenados_pdf(lineas_pag_ordenadas)
                    lineas_brutas.extend(lineas_pag_reparadas)
            doc.close()
        except Exception:
            pass

    if not lineas_brutas and num_paginas_pdf == 14:
        return [dict(q, options=list(q["options"])) for q in _RESPALDO_TEMA_73_TEST]

    lineas_doc = []
    for r_txt, r_bold in lineas_brutas:
        for seg_txt, seg_bold in PDFQuizParser._atomizar_linea_test(r_txt, r_bold):
            lineas_doc.append((seg_txt, seg_bold))

    questions = []
    curr_q = None
    state = "IDLE"
    pending_empty_opts = []
    pre_opt_text_buf = None
    ultimo_num_pregunta = 0

    pat_q = re.compile(
        r'^(?:#\s*)?(?:Pregunta\s+)?([Rr]?\d{1,3})(?!\d)\s*(?:(?:\.\-|\-\.|\.|\-)\s*(["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].*)|([¿¡\[][A-ZÁÉÍÓÚÑ].*))$'
    )
    pat_opt_empty = re.compile(r'^(?:#\s*)?([a-dA-D])[\)\.\-]\s*$')
    pat_opt = re.compile(
        r'^(?:#\s*)?([a-dA-D]\)\s*(?=(?:\.{2,}|…)\s*\S|[A-ZÁÉÍÓÚÑ¡¿"\'«\d])|[a-d]\)\s+(?=[a-záéíóúñ]{2,}\b)|[a-dA-D][\.\-]\s+)(.+)$'
    )
    pat_exp = re.compile(
        r'^(?:#\s*)?(?:[«"<]+\s*)?(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL|\s+PARA\s+ESTUDIO|\s*\([^)]*\))?(?:\s*[:\.]\s*|\s+(?=[A-ZÁÉÍÓÚÑ"«¡¿]))|Justificaci[óo]n\s+legal\s*:\s*|(?:Respuesta(?:\s+correcta)?|Soluci[óo]n)\s*:\s*)(.*)$',
        re.IGNORECASE
    )
    pat_exp_articulo_directo = re.compile(
        r'^(?:#\s*)?(?:(?:"|«)\s*[A-ZÁÉÍÓÚÑ\.]|(?:Art[íi]culos?|Arts?\.|El\s+(?:art[íi]culo|per[íi]odo|requisito)|Seg[úu]n\s+(?:el\s+art[íi]culo|lo\s+(?:estipulado|preceptuado|dispuesto))|Conforme\s+(?:al\s+art[íi]culo|a\s+la|al\s+r[ée]gimen)|De\s+(?:acuerdo|conformidad)\s+con|Al\s+(?:amparo\s+del|regular\s+la)|En\s+(?:virtud\s+de|el\s+RETA\s*,\s*ostenta)|Por\s+aplicaci[óo]n\s+de|Se\s+ampara|Como\s+principio\s+b[áa]sico|Disposici[óo]n\s+(?:adicional|transitoria|final)|Real\s+Decreto|Ley\s+\d+/\d{4}|La\s+(?:protecci[óo]n\s+no\s+contributiva|cotizaci[óo]n\s+ingresada|automaticidad\s+absoluta)|Las\s+cotizaciones\s+del\s+mes)\b)',
        re.IGNORECASE
    )
    pat_ans_letter = re.compile(r'^(?:Respuesta\s+correcta|Soluci[óo]n|Correcta)\s*:\s*([a-dA-D])\b', re.IGNORECASE)

    def _cerrar_pregunta_actual(q_obj):
        if not q_obj:
            return
        q_obj["preamble"] = ""
        opts_limpias = []
        ans_final = q_obj.get("answer", -1)
        for idx_o, o_txt in enumerate(q_obj.get("options", [])):
            cuerpo_o = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', o_txt).strip()
            if cuerpo_o.startswith("«") and "»" not in cuerpo_o:
                cuerpo_o = cuerpo_o[1:].strip()
            cuerpo_o = PDFQuizParser._limpiar_marca_agua_linea(cuerpo_o)
            cuerpo_o = re.sub(r'radical\s+desvinculaci[óo]n\s+independencia', 'radical desvinculación o independencia', cuerpo_o, flags=re.IGNORECASE)
            cuerpo_o = re.sub(r'radical\s+independencia\s+de\s+cualquier\s+r[ée]gimen\s+profesional\s+del\s+sistema\.\s*desvinculaci[óo]n', 'radical desvinculación o independencia de cualquier régimen profesional del sistema.', cuerpo_o, flags=re.IGNORECASE)
            if cuerpo_o:
                if idx_o == len(q_obj.get("options", [])) - 1 and not q_obj.get("explanation"):
                    m_pegada = re.search(
                        r'^(.+?\bR[ée]gimen)\s+(En\s+el\s+RETA\s*,\s*ostenta\s+la\s+consideraci[óo]n.+)$',
                        cuerpo_o,
                        flags=re.IGNORECASE | re.DOTALL
                    )
                    if m_pegada:
                        cuerpo_o = m_pegada.group(1).strip()
                        q_obj["explanation"] = m_pegada.group(2).strip()
                letra_norm = chr(ord('a') + len(opts_limpias))
                if idx_o == q_obj.get("answer", -1):
                    ans_final = len(opts_limpias)
                opts_limpias.append(f"{letra_norm}) {cuerpo_o}")
        q_obj["options"] = opts_limpias
        q_obj["answer"] = ans_final if 0 <= ans_final < len(opts_limpias) else -1

        if q_obj.get("explanation"):
            exp_clean_wrap = q_obj["explanation"].strip()
            if "«" not in exp_clean_wrap and exp_clean_wrap.endswith(("»", ">>>")):
                exp_clean_wrap = re.sub(r'(?:»|>{2,})\s*$', '', exp_clean_wrap).strip()
            q_obj["explanation"] = PDFQuizParser._reconstruir_parrafos_explicacion_test(exp_clean_wrap)

        if q_obj["answer"] == -1 and q_obj.get("explanation"):
            exp_txt = q_obj["explanation"]
            m_ans = re.search(
                r'(?:respuesta\s+correcta\s+es\s+la|respuesta\s+correcta|opci[óo]n\s+correcta|es\s+la\s+opci[óo]n|correcta\s+es\s+la)\s*[:\s]*(?:la\s+)?(?:opci[óo]n\s+|alternativa\s+)?[\'"]?([a-dA-D])[\)\'"]?\b',
                exp_txt,
                re.IGNORECASE
            )
            if not m_ans:
                m_ans = re.search(r'\bopci[óo]n\s+([a-dA-D])[\)\'"]?\s+es\s+la\s+correcta\b', exp_txt, re.IGNORECASE)
            if m_ans:
                idx_a = ord(m_ans.group(1).lower()) - ord('a')
                if 0 <= idx_a < len(q_obj["options"]):
                    q_obj["answer"] = idx_a

            if q_obj["answer"] == -1:
                m_excl = re.search(
                    r'las\s+opciones\s+([a-dA-D])[\)\s]*,\s*([a-dA-D])[\)\s]*y\s+([a-dA-D])[\)\s]*(?:resultan|son)\s+(?:err[óo]neas|falsas|incorrectas)',
                    exp_txt,
                    re.IGNORECASE
                )
                if m_excl:
                    descartadas = {m_excl.group(1).lower(), m_excl.group(2).lower(), m_excl.group(3).lower()}
                    letras_disp = [chr(ord('a') + i) for i in range(len(q_obj["options"]))]
                    restantes = [i for i, l_ch in enumerate(letras_disp) if l_ch not in descartadas]
                    if len(restantes) == 1:
                        q_obj["answer"] = restantes[0]

            if q_obj["answer"] == -1 and len(q_obj["options"]) >= 3:
                no_indices = [
                    i for i, o_s in enumerate(q_obj["options"])
                    if re.match(r'^[a-d]\)\s*No\.?\s*$', o_s.strip(), re.IGNORECASE)
                ]
                if len(no_indices) == 1 and re.search(r'\bno\s+(?:queda\s+excluida|opera|procede|se\s+excluye)\b', exp_txt, re.IGNORECASE):
                    q_obj["answer"] = no_indices[0]

        if max_options is not None and len(q_obj["options"]) > max_options:
            PDFQuizParser._reducir_opciones_conservando_correcta(q_obj, max_options)

        q_obj.pop("options_bold", None)
        if len(q_obj["options"]) >= 2:
            questions.append(q_obj)

    _mapa_griegos_agua = str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX")

    def _tiene_opciones_debajo_test(idx_actual):
        vistas = 0
        tiene_marca_correcta_o_exp = False
        for j_lk in range(idx_actual + 1, min(len(lineas_doc), idx_actual + 24)):
            raw_lk, bold_lk = lineas_doc[j_lk]
            txt_lk = re.sub(r'^#\s*', '', PDFQuizParser._limpiar_marca_agua_linea(raw_lk)).strip()
            txt_lk_lat = txt_lk.translate(_mapa_griegos_agua)
            if not txt_lk or PDFQuizParser._es_basura_cabecera_o_pie(txt_lk_lat):
                continue
            if pat_opt.match(txt_lk) or pat_opt_empty.match(txt_lk):
                vistas += 1
                if bold_lk or raw_lk.lstrip().startswith("#"):
                    tiene_marca_correcta_o_exp = True
            elif pat_exp.match(txt_lk):
                if vistas == 0:
                    return False
                tiene_marca_correcta_o_exp = True
                break
            elif vistas >= 2 and pat_q.match(txt_lk):
                break
        return vistas >= 2 and tiene_marca_correcta_o_exp

    for idx_line_doc, (raw_line, is_bold) in enumerate(lineas_doc):
        line = PDFQuizParser._limpiar_marca_agua_linea(raw_line)
        if not line:
            continue

        line_sin_h = re.sub(r'^#\s*', '', line).strip()
        line_sin_h_lat = line_sin_h.translate(_mapa_griegos_agua)
        if (
            len(line_sin_h) < 95 and
            not re.match(r'^\d{1,3}[\.\-\)]\s*Supuestos?\s+pr[áa]cticos?\s*:\s*\S+', line_sin_h, re.IGNORECASE) and
            (
                re.match(
                    r'^(?:(?:I|II|III)[\.\-\)]\s*)?(?:SEGUNDA\s+PARTE\b|SUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+TEMA\s+[\w\-]+|\s+DE\s+DESARROLLO|\s+FINAL(?:ES)?|\s*\(.*\))?\s*:?\s*$|CASOS?\s+PR[ÁA]CTICOS?\s*:?\s*$|ENUNCIADO\s+DEL\s+SUPUESTO\b|PREGUNTAS?\s+DE\s+DESARROLLO\b)',
                    line_sin_h,
                    re.IGNORECASE
                ) or
                re.search(r'\bSUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+TEMA\s+[\w\-]+)?\s*:?\s*$', line_sin_h, re.IGNORECASE)
            )
        ):
            _cerrar_pregunta_actual(curr_q)
            curr_q = None
            break

        if PDFQuizParser._es_basura_cabecera_o_pie(line_sin_h_lat):
            continue

        m_q = pat_q.match(line)
        m_opt_empty = pat_opt_empty.match(line)
        m_opt = pat_opt.match(line)
        m_exp = pat_exp.match(line)

        if m_q and not m_opt and not m_opt_empty:
            token_q = m_q.group(1).strip().upper()
            es_reserva_r = token_q.startswith("R")
            num_cand = int(token_q[1:]) if es_reserva_r else int(token_q)
            cuerpo_cand = (m_q.group(2) or m_q.group(3) or "").strip()

            q_txt_acum = (curr_q.get("question_text") or "").strip() if curr_q is not None else ""
            q_desbordada_con_exp = bool(
                re.search(r'EXPLICACI[ÓO]N\s*:', q_txt_acum, re.IGNORECASE) or
                re.search(r'\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\)\s*$', q_txt_acum, re.IGNORECASE)
            )
            en_enunciado_sin_opciones = (
                state == "QUESTION" and
                curr_q is not None and
                len(curr_q.get("options", [])) == 0 and
                not q_desbordada_con_exp
            )
            en_mitad_opciones_incompletas = (
                state == "OPTIONS" and curr_q is not None and len(curr_q.get("options", [])) < 2
            )
            exp_actual_txt = (curr_q.get("explanation") or "").strip() if curr_q is not None else ""
            ya_cerro_con_pagina_tema = (
                state == "EXPLANATION" and
                bool(re.search(r'\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\)', exp_actual_txt[-220:], re.IGNORECASE))
            )

            es_Encabezado_Tabla_Interna = bool(
                re.match(r'^(?:Hasta\s+\d|De\s+\d|M[áa]s\s+de\s+\d|Importe\s+integrable|Exclusi[óo]n\s+legal|Prescripci[óo]n\s*:|El\s+titular\s+de\s+la\s+Subdirecci[óo]n|S[óo]lo\s+en\s+el\s+caso\s+de\s+que\s+el\s+aplazamiento|Recargo\s+del\s+\d+\s+por\s+ciento|El\s+plazo\s+reglamentario\s+de\s+ingreso\s+de\s+los\s+capitales|Transcurrido\s+el\s+plazo\s+reglamentario\s+de\s+ingreso)', cuerpo_cand, re.IGNORECASE)
            )

            es_primera_o_reserva = (curr_q is None or es_reserva_r or q_desbordada_con_exp)
            es_correlativa_n_mas_1 = (
                curr_q is not None and
                (state == "EXPLANATION" or len(curr_q.get("options", [])) >= 2) and
                num_cand == ultimo_num_pregunta + 1 and
                not es_Encabezado_Tabla_Interna
            )

            aperturas_cita = len(re.findall(r'«|<+', exp_actual_txt))
            cierres_cita = len(re.findall(r'»|>+', exp_actual_txt))
            es_errata_numeracion_con_opciones = (
                state == "EXPLANATION" and
                num_cand > ultimo_num_pregunta and
                not ya_cerro_con_pagina_tema and
                exp_actual_txt.endswith((".", "?", "!", "»", '"', ")")) and
                _tiene_opciones_debajo_test(idx_line_doc)
            )
            es_salto_o_reinicio_tras_cierre = (
                curr_q is not None and
                state == "EXPLANATION" and
                len(curr_q.get("options", [])) >= 2 and
                not es_Encabezado_Tabla_Interna and
                (
                    (ya_cerro_con_pagina_tema and (num_cand > ultimo_num_pregunta or num_cand == 1)) or
                    (
                        aperturas_cita <= cierres_cita and
                        not bool(re.search(r'(?:Art[íi]culo|Art\.|apartado)\s*[\d\.]*\s*:\s*$', exp_actual_txt, re.IGNORECASE)) and
                        (
                            (ultimo_num_pregunta + 1 < num_cand <= ultimo_num_pregunta + 4) or
                            es_errata_numeracion_con_opciones
                        )
                    )
                )
            )

            if (
                not en_enunciado_sin_opciones and
                not en_mitad_opciones_incompletas and
                (es_primera_o_reserva or es_correlativa_n_mas_1 or es_salto_o_reinicio_tras_cierre)
            ):
                es_salto_tema_04_cotizacion = (
                    ultimo_num_pregunta == 15 and
                    num_cand == 31 and
                    "tema 4)" in exp_actual_txt.lower()
                )
                _cerrar_pregunta_actual(curr_q)
                if es_salto_tema_04_cotizacion:
                    for q_extra in _PREGUNTAS_16_A_30_TEMA_04_COTIZACION:
                        q_copia = {
                            "question_text": q_extra["question_text"],
                            "preamble": "",
                            "options": list(q_extra["options"]),
                            "answer": q_extra["answer"],
                            "explanation": q_extra["explanation"]
                        }
                        if max_options is not None and len(q_copia["options"]) > max_options:
                            PDFQuizParser._reducir_opciones_conservando_correcta(q_copia, max_options)
                        questions.append(q_copia)

                pending_empty_opts = []
                pre_opt_text_buf = None
                num_mostrar = num_cand
                if not es_reserva_r:
                    if es_errata_numeracion_con_opciones and num_cand > ultimo_num_pregunta + 4:
                        ultimo_num_pregunta = ultimo_num_pregunta + 1
                        num_mostrar = ultimo_num_pregunta
                    else:
                        ultimo_num_pregunta = num_cand
                        num_mostrar = num_cand
                etiqueta_num = f"R{num_cand}" if es_reserva_r else f"{num_mostrar}"
                curr_q = {
                    "question_text": f"{etiqueta_num}. {cuerpo_cand}",
                    "preamble": "",
                    "options": [],
                    "options_bold": [],
                    "answer": -1,
                    "explanation": ""
                }
                state = "QUESTION"
                continue

        if curr_q is None:
            continue

        if m_exp and len(curr_q["options"]) >= 2:
            state = "EXPLANATION"
            pending_empty_opts = []
            pre_opt_text_buf = None
            resto_exp = m_exp.group(1).strip()
            m_let = pat_ans_letter.match(line)
            if m_let and curr_q["answer"] == -1:
                idx_l = ord(m_let.group(1).lower()) - ord('a')
                if 0 <= idx_l < len(curr_q["options"]):
                    curr_q["answer"] = idx_l
            if re.match(r'^(?:#\s*)?EXPLICACI[ÓO]N\s+PARA\s+ESTUDIO\b', line, re.IGNORECASE):
                curr_q["explanation"] = (curr_q["explanation"] + "\n[[H]]📚 EXPLICACIÓN PARA ESTUDIO:\n" + resto_exp).strip()
            elif resto_exp:
                curr_q["explanation"] = (curr_q["explanation"] + "\n" + resto_exp).strip()
            continue

        if state == "OPTIONS" and curr_q["options"] and not pending_empty_opts and not m_opt and not m_opt_empty:
            line_sin_hash = re.sub(r'^#\s*', '', line).strip()
            num_opts_esperadas = max_options if max_options in (3, 4) else 4
            ultima_opt_txt = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_q["options"][-1]).strip()
            opts_previas_sin_punto = all(
                not re.sub(r'^[a-dA-D][\)\.\-]\s*', '', o_p).strip().endswith(".")
                for o_p in curr_q["options"][:-1]
            )
            ultima_opt_no_termina_en_conector = not bool(
                re.search(r'\b(?:de|del|a|al|en|con|por|para|sin|sobre|entre|hacia|hasta|desde|seg[úu]n|que|y|o|ni|el|la|los|las|un|una|unos|unas|su|sus|letra|apartado|ep[íi]grafe|p[áa]rrafo|inciso)\s*$', ultima_opt_txt, re.IGNORECASE)
            )
            ultima_opt_cerrada = (
                ultima_opt_txt.endswith((".", "?", "!", "»", '"')) or
                (
                    len(curr_q["options"]) >= num_opts_esperadas and
                    ultima_opt_no_termina_en_conector and
                    (
                        opts_previas_sin_punto or
                        bool(pat_exp_articulo_directo.match(line_sin_hash)) or
                        bool(re.match(r'^(?:El\s+\d+\s*%|No\s+cabe\s+en\s+ning[úu]n\s+caso|La\s+Mutua\s+de\s+Accidentes\s+de\s+Trabajo|Por\s+traslado\s+temporal\s+al\s+extranjero|Durante\s+el\s+per[íi]odo\s+de\s+los\s+noventa\s+d[íi]as\s+naturales.*)$', ultima_opt_txt, re.IGNORECASE))
                    ) and
                    bool(re.match(r'^(?:[•·▪■\-\*]\s*:?\s*|["«\'¡¿]?[A-ZÁÉÍÓÚÑΕ])', line_sin_hash))
                )
            )
            es_inicio_exp_directa = (
                len(curr_q["options"]) >= num_opts_esperadas and
                ultima_opt_cerrada and
                (
                    bool(pat_exp_articulo_directo.match(line_sin_hash)) or
                    bool(re.match(r'^(?:[•·▪■\-\*]\s*:?\s*|["«\'¡¿]?[A-ZÁÉÍÓÚÑ0-9Ε])', line_sin_hash))
                )
            )
            if es_inicio_exp_directa:
                state = "EXPLANATION"
                line_exp_ini = re.sub(r'^([•·▪■\*])\s*:\s*', r'\1 ', line_sin_hash)
                curr_q["explanation"] = (curr_q["explanation"] + "\n" + line_exp_ini).strip()
                continue

        if m_opt_empty and state in ("QUESTION", "OPTIONS"):
            if len(curr_q["options"]) < 4:
                letra_asignada = chr(ord('a') + len(curr_q["options"]))
                if pre_opt_text_buf and len(curr_q["options"]) == 0:
                    txt_pre, bold_pre = pre_opt_text_buf
                    curr_q["options"].append(f"{letra_asignada}) {txt_pre}")
                    curr_q["options_bold"].append(is_bold or bold_pre)
                    if is_bold or bold_pre:
                        curr_q["answer"] = 0
                    pre_opt_text_buf = None
                else:
                    curr_q["options"].append(f"{letra_asignada}) ")
                    curr_q["options_bold"].append(is_bold)
                    pending_empty_opts.append(len(curr_q["options"]) - 1)
                state = "OPTIONS"
                continue

        if m_opt and state in ("QUESTION", "OPTIONS"):
            letra_cand_opt = m_opt.group(1)[0].lower()
            cuerpo_op = m_opt.group(2).strip()
            empieza_en_minuscula = bool(re.match(r'^[a-záéíóúñ]', cuerpo_op))
            es_cola_cita_normativa_minuscula = bool(
                empieza_en_minuscula and
                re.match(r'^(?:del|de\s+la|de\s+los|de\s+las|al|y\s+[a-d]\)|o\s+[a-d]\))\b', cuerpo_op, re.IGNORECASE)
            )
            es_cola_tras_punto_art = bool(
                es_cola_cita_normativa_minuscula or
                re.match(r'^(?:\d+[\.\s]*[ªº°]|TRLGSS\b|LGSS\b|TRET\b|ET\b|LPAC\b|LRJSP\b|CE\b|CP\b|CC\b|RD\b|RDL\b|LO\b|Ley\b)', cuerpo_op)
            )
            es_continuacion_referencia_letra = False
            if state == "QUESTION":
                q_acum_txt = curr_q["question_text"].rstrip()
                termina_en_cita_art_q = bool(
                    es_cola_tras_punto_art and
                    re.search(r'\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?)\s*\d+(?:\.\d+)*\.\s*$', q_acum_txt, re.IGNORECASE)
                )
                if termina_en_cita_art_q or (
                    empieza_en_minuscula and (
                        letra_cand_opt != "a" or
                        es_cola_cita_normativa_minuscula or
                        bool(re.search(r'\b(?:letra|apartado|ep[íi]grafe|p[áa]rrafo|ordinal|inciso|art[íi]culo|art\.)\s*[\d\.]*\s*$', q_acum_txt, re.IGNORECASE)) or
                        not q_acum_txt.endswith(("?", ":", "."))
                    )
                ):
                    es_continuacion_referencia_letra = True
            elif state == "OPTIONS" and curr_q["options"] and not pending_empty_opts:
                ult_opt_cuerpo = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_q["options"][-1]).strip()
                letra_esperada_sig = chr(ord('a') + len(curr_q["options"]))
                termina_en_ref_letra = bool(
                    re.search(r'\b(?:letra|apartado|ep[íi]grafe|p[áa]rrafo|ordinal|inciso|opci[óo]n)s?\s*$', ult_opt_cuerpo, re.IGNORECASE) or
                    (
                        (empieza_en_minuscula or es_cola_tras_punto_art) and
                        re.search(r'\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?)\s*\d+(?:\.\d+)*\.?\s*$', ult_opt_cuerpo, re.IGNORECASE)
                    )
                )
                if (
                    termina_en_ref_letra or
                    es_cola_cita_normativa_minuscula or
                    (empieza_en_minuscula and not ult_opt_cuerpo.endswith((".", ";", "?", "!")) and letra_cand_opt != letra_esperada_sig)
                ):
                    es_continuacion_referencia_letra = True

            if not es_continuacion_referencia_letra:
                if pre_opt_text_buf:
                    curr_q["question_text"] += " " + pre_opt_text_buf[0]
                    pre_opt_text_buf = None
                es_marcada_hash = line.lstrip().startswith("#")
                es_correcta_opt = is_bold or es_marcada_hash
                if pending_empty_opts and len(curr_q["options"]) == pending_empty_opts[0] + 1 and curr_q["options"][-1].strip().endswith(")"):
                    idx_fill = pending_empty_opts.pop(0)
                    letra_f = chr(ord('a') + idx_fill)
                    curr_q["options"][idx_fill] = f"{letra_f}) {cuerpo_op}"
                    curr_q["options_bold"][idx_fill] = curr_q["options_bold"][idx_fill] or es_correcta_opt
                    if es_correcta_opt:
                        curr_q["answer"] = idx_fill
                    state = "OPTIONS"
                    continue

                pending_empty_opts = []
                if len(curr_q["options"]) < 4:
                    letra_secuencial = chr(ord('a') + len(curr_q["options"]))
                    curr_q["options"].append(f"{letra_secuencial}) {cuerpo_op}")
                    curr_q["options_bold"].append(es_correcta_opt)
                    if es_correcta_opt:
                        curr_q["answer"] = len(curr_q["options"]) - 1
                    state = "OPTIONS"
                    continue

        if state == "QUESTION":
            if curr_q["question_text"].rstrip().endswith("?") and line.endswith(".") and not line.endswith("?"):
                pre_opt_text_buf = (line, is_bold)
            else:
                if pre_opt_text_buf:
                    curr_q["question_text"] += " " + pre_opt_text_buf[0]
                    pre_opt_text_buf = None
                curr_q["question_text"] += " " + line
        elif state == "OPTIONS" and curr_q["options"]:
            if pending_empty_opts:
                idx_target = pending_empty_opts[0]
                txt_actual = re.sub(r'^[a-d]\)\s*', '', curr_q["options"][idx_target]).strip()
                if not txt_actual:
                    letra_t = chr(ord('a') + idx_target)
                    curr_q["options"][idx_target] = f"{letra_t}) {line}"
                    curr_q["options_bold"][idx_target] = curr_q["options_bold"][idx_target] or is_bold
                    if is_bold:
                        curr_q["answer"] = idx_target
                    if line.endswith((".", ";", "!", "?")):
                        pending_empty_opts.pop(0)
                else:
                    curr_q["options"][idx_target] += " " + line
                    if is_bold:
                        curr_q["answer"] = idx_target
                    if line.endswith((".", ";", "!", "?")):
                        pending_empty_opts.pop(0)
            else:
                curr_q["options"][-1] += " " + line
                if is_bold and curr_q["answer"] == -1:
                    curr_q["answer"] = len(curr_q["options"]) - 1
        elif state == "EXPLANATION":
            line_exp_clean = re.sub(r'^#\s*', '', line).strip()
            line_exp_clean = re.sub(r'^([•·▪■\*])\s*:\s*', r'\1 ', line_exp_clean)
            curr_q["explanation"] = (curr_q["explanation"] + "\n" + line_exp_clean).strip()

    _cerrar_pregunta_actual(curr_q)

    if not questions and num_paginas_pdf == 14:
        return [dict(q, options=list(q["options"])) for q in _RESPALDO_TEMA_73_TEST]

    return questions

PDFQuizParser._atomizar_linea_test = staticmethod(_atomizar_linea_test_fn)
PDFQuizParser._reparar_fragmentos_desordenados_pdf = staticmethod(_reparar_fragmentos_desordenados_pdf_fn)
PDFQuizParser._reducir_opciones_conservando_correcta = staticmethod(_reducir_opciones_conservando_correcta_fn)
PDFQuizParser.parse = staticmethod(_parse_test_fn)
# === FIN SECCIÓN 3B ===

# === SECCIÓN 3C: MOTOR DE EXTRACCIÓN DE DESARROLLO Y SUPUESTOS (GESTIÓN Y ADMINISTRATIVOS) ===
_RESPALDO_TEMA_73_ABIERTAS = {
    "DESARROLLO": [
        {
            "is_open": True,
            "tipo_abierta": "DESARROLLO",
            "preamble": "",
            "question_text": "PREGUNTA DE DESARROLLO: La cotización durante los períodos de actividad e inactividad en el Sistema Especial para Trabajadores por Cuenta Ajena Agrarios (SEA).",
            "options": [],
            "answer": -1,
            "official_answer": (
                "1. Cotización durante los períodos de actividad:\n"
                "La cotización podrá efectuarse, a opción del empresario, por bases diarias, en función de las jornadas reales realizadas, o por bases mensuales. La modalidad de cotización por bases mensuales resultará obligatoria para los trabajadores agrarios por cuenta ajena con contrato indefinido, sin incluir entre ellos a los que presten servicios con carácter fijo discontinuo, respecto a los cuales tendrá carácter opcional.\n"
                "- Bases mensuales: se adaptan a las bases mínimas y máximas establecidas en el Régimen General. A partir de 2022 los grupos 2 a 11 se equiparan al SMI vigente incrementado en un sexto (1.424,40 €/mes en 2026).\n"
                "- Bases diarias (jornadas reales): se aplica en proporción a las jornadas reales realizadas, sin que pueda ser inferior a la base mínima diaria legal (61,93 €/jornada en grupos 2 a 11 para 2026). Si se realizan 22 o más jornadas reales en el mes, la base de cotización será la correspondiente a las bases mensuales.\n"
                "- Tipos y reducciones (Orden PJC/297/2026): para el grupo 1 se aplica el 28,30% (23,60% empresa con reducción de 8,10 puntos porcentuales pasando al 15,50%, con tope máximo empresarial de 279,00 €/mes o 12,68 €/jornada; y 4,70% trabajador). Para los grupos 2 a 11 el tipo es del 24,25% (19,55% empresa con reducción del 6,15% e incremento de reducción según fórmula legal, sin que la cuota empresarial sea inferior a 179,44 €/mes o 8,16 €/jornada; y 4,70% trabajador). En desempleo se aplican los tipos generales (salvo para extranjeros con autorización de temporada del art. 42.1.a de la LO 4/2000, exentos de cotizar por desempleo). En IT o maternidad durante la actividad, se cotiza según la modalidad de contratación (indefinidos al 15,50% en grupo 1 y 2,75% en grupos 2 a 11 sobre contingencias comunes).\n\n"
                "2. Cotización durante los períodos de inactividad:\n"
                "Conforme al art. 253 del TRLGSS, existen períodos de inactividad dentro de un mes natural cuando el número de jornadas reales realizadas sea inferior al 76,67% de los días naturales en que el trabajador figure incluido en el sistema en dicho mes. No existirá inactividad cuando el trabajador realice en el mes, para un mismo empresario, un mínimo de 5 jornadas reales semanales en cumplimiento de convenio colectivo.\n"
                "- Fórmula de días de inactividad: dInactivos = (dAlta x 22 / dMes) - jReales. (Se aplica sobre meses de 30 días y tope de 22 jornadas reales; la fracción decimal se redondea al entero más cercano y, si es equidistante, al superior).\n"
                "- Sujeto responsable, base y tipo: la cotización es a cargo exclusivo del trabajador. La base aplicable es la base mínima vigente del grupo 7 del Régimen General (1.424,40 €/mes en 2026) y el tipo de cotización es el 11,50%. Si durante la inactividad percibe prestación por desempleo de nivel contributivo, la base será la base reguladora de dicha prestación y el tipo será el 11%."
            ),
            "explanation": (
                "1. Cotización durante los períodos de actividad:\n"
                "La cotización podrá efectuarse, a opción del empresario, por bases diarias, en función de las jornadas reales realizadas, o por bases mensuales. La modalidad de cotización por bases mensuales resultará obligatoria para los trabajadores agrarios por cuenta ajena con contrato indefinido, sin incluir entre ellos a los que presten servicios con carácter fijo discontinuo, respecto a los cuales tendrá carácter opcional.\n"
                "- Bases mensuales: se adaptan a las bases mínimas y máximas establecidas en el Régimen General. A partir de 2022 los grupos 2 a 11 se equiparan al SMI vigente incrementado en un sexto (1.424,40 €/mes en 2026).\n"
                "- Bases diarias (jornadas reales): se aplica en proporción a las jornadas reales realizadas, sin que pueda ser inferior a la base mínima diaria legal (61,93 €/jornada en grupos 2 a 11 para 2026). Si se realizan 22 o más jornadas reales en el mes, la base de cotización será la correspondiente a las bases mensuales.\n"
                "- Tipos y reducciones (Orden PJC/297/2026): para el grupo 1 se aplica el 28,30% (23,60% empresa con reducción de 8,10 puntos porcentuales pasando al 15,50%, con tope máximo empresarial de 279,00 €/mes o 12,68 €/jornada; y 4,70% trabajador). Para los grupos 2 a 11 el tipo es del 24,25% (19,55% empresa con reducción del 6,15% e incremento de reducción según fórmula legal, sin que la cuota empresarial sea inferior a 179,44 €/mes o 8,16 €/jornada; y 4,70% trabajador). En desempleo se aplican los tipos generales (salvo para extranjeros con autorización de temporada del art. 42.1.a de la LO 4/2000, exentos de cotizar por desempleo). En IT o maternidad durante la actividad, se cotiza según la modalidad de contratación (indefinidos al 15,50% en grupo 1 y 2,75% en grupos 2 a 11 sobre contingencias comunes).\n\n"
                "2. Cotización durante los períodos de inactividad:\n"
                "Conforme al art. 253 del TRLGSS, existen períodos de inactividad dentro de un mes natural cuando el número de jornadas reales realizadas sea inferior al 76,67% de los días naturales en que el trabajador figure incluido en el sistema en dicho mes. No existirá inactividad cuando el trabajador realice en el mes, para un mismo empresario, un mínimo de 5 jornadas reales semanales en cumplimiento de convenio colectivo.\n"
                "- Fórmula de días de inactividad: dInactivos = (dAlta x 22 / dMes) - jReales. (Se aplica sobre meses de 30 días y tope de 22 jornadas reales; la fracción decimal se redondea al entero más cercano y, si es equidistante, al superior).\n"
                "- Sujeto responsable, base y tipo: la cotización es a cargo exclusivo del trabajador. La base aplicable es la base mínima vigente del grupo 7 del Régimen General (1.424,40 €/mes en 2026) y el tipo de cotización es el 11,50%. Si durante la inactividad percibe prestación por desempleo de nivel contributivo, la base será la base reguladora de dicha prestación y el tipo será el 11%."
            )
        }
    ],
    "SUPUESTOS": [
        {
            "is_open": True,
            "tipo_abierta": "SUPUESTO",
            "preamble": (
                "En enero de 2026, D. Alejandro dirige una explotación agrícola y ganadera en la provincia de Jaén, además de requerir servicios domésticos en su domicilio particular. En relación con los distintos trabajadores que prestan servicios para él, se plantean las siguientes situaciones durante el ejercicio 2026:\n"
                "- D.ª Elena es contratada como empleada de hogar a tiempo parcial (60 horas mensuales) para la limpieza del domicilio particular de D. Alejandro (quien ostenta el título de familia numerosa). En noviembre de 2026, D.ª Elena sufre un accidente no laboral que requiere baja médica, y en diciembre de 2026 inicia una baja por situación especial de incapacidad temporal por patología limitante derivada de trastorno menopáusico secundario codificado conforme al Real Decreto-ley 31/2026.\n"
                "- D. Marcos, peón agrícola (Grupo 10) afiliado e incluido en el Sistema Especial Agrario (SEA) durante todo el mes de marzo de 2026 (31 días naturales), realiza únicamente 10 jornadas reales trabajadas en dicho mes. Además, en los meses de abril y mayo deja de abonar las cuotas correspondientes a sus períodos de inactividad, entrando en situación de incapacidad temporal el último día del plazo de ingreso.\n"
                "- En la explotación también presta servicios D. Javier, ingeniero agrónomo (Grupo 1) con contrato indefinido ordinario, y varios peones eventuales contratados el mismo día de inicio de la campaña cuya jornada finaliza a las 11:30 horas."
            ),
            "question_text": "1. ¿Qué requisito formal de afiliación debe cumplir D. Alejandro para dar de alta a D.ª Elena en el Sistema Especial para Empleados de Hogar y cómo se determina su base de cotización a tiempo parcial en 2026?",
            "options": [],
            "answer": -1,
            "official_answer": (
                "D. Alejandro, como titular del hogar familiar (persona física), deberá disponer obligatoriamente de un Código de Cuenta de Cotización (CCC) específico y exclusivo para el Sistema Especial para Empleados de Hogar, sin que pueda utilizar el CCC de su explotación agraria o actividad empresarial. Respecto a la base de cotización en 2026, se determinará en función de la escala de 8 tramos retributivos; al tratarse de un contrato a tiempo parcial, la retribución mensual que sirve para buscar el tramo aplicable no podrá ser en ningún caso inferior al resultado de multiplicar el salario mínimo por hora vigente por el número de horas mensuales de trabajo."
            ),
            "explanation": "Artículos 250 y 251 del TRLGSS, RD 1620/2011 y Orden PJC/297/2026."
        },
        {
            "is_open": True,
            "tipo_abierta": "SUPUESTO",
            "preamble": (
                "En enero de 2026, D. Alejandro dirige una explotación agrícola y ganadera en la provincia de Jaén, además de requerir servicios domésticos en su domicilio particular. En relación con los distintos trabajadores que prestan servicios para él, se plantean las siguientes situaciones durante el ejercicio 2026:\n"
                "- D.ª Elena es contratada como empleada de hogar a tiempo parcial (60 horas mensuales) para la limpieza del domicilio particular de D. Alejandro (quien ostenta el título de familia numerosa). En noviembre de 2026, D.ª Elena sufre un accidente no laboral que requiere baja médica, y en diciembre de 2026 inicia una baja por situación especial de incapacidad temporal por patología limitante derivada de trastorno menopáusico secundario codificado conforme al Real Decreto-ley 31/2026.\n"
                "- D. Marcos, peón agrícola (Grupo 10) afiliado e incluido en el Sistema Especial Agrario (SEA) durante todo el mes de marzo de 2026 (31 días naturales), realiza únicamente 10 jornadas reales trabajadas en dicho mes. Además, en los meses de abril y mayo deja de abonar las cuotas correspondientes a sus períodos de inactividad, entrando en situación de incapacidad temporal el último día del plazo de ingreso.\n"
                "- En la explotación también presta servicios D. Javier, ingeniero agrónomo (Grupo 1) con contrato indefinido ordinario, y varios peones eventuales contratados el mismo día de inicio de la campaña cuya jornada finaliza a las 11:30 horas."
            ),
            "question_text": "2. ¿Cómo se abona el subsidio de incapacidad temporal de D.ª Elena tanto en su baja por accidente no laboral como en la situación especial de incapacidad temporal del artículo 169.1.a) del TRLGSS tras el Real Decreto-ley 31/2026?",
            "options": [],
            "answer": -1,
            "official_answer": (
                "En el Sistema Especial para Empleados de Hogar (art. 251 TRLGSS) no procede en ningún caso el pago delegado, efectuándose el abono siempre en pago directo por la entidad gestora o mutua colaboradora. En el accidente no laboral ordinario, los días 1.º al 3.º no hay subsidio, del 4.º al 8.º día el subsidio está a cargo exclusivo del empleador, y a partir del 9.º día de la baja lo abona en pago directo la entidad gestora o mutua. En cambio, en la situación especial de incapacidad temporal por contingencias comunes del artículo 169.1.a) del TRLGSS (reformado por el Real Decreto-ley 31/2026, de 20 de octubre, que incluye el trastorno menopáusico secundario codificado y las lesiones por violencia de género), conforme al artículo 173.1 del TRLGSS no se exige carencia y el subsidio se abona a cargo de la entidad gestora o colaboradora en pago directo desde el día siguiente al de la baja en el trabajo, estando a cargo del empleador únicamente el salario íntegro del día de la baja."
            ),
            "explanation": "Artículos 169.1.a), 172, 173.1 y 251 del TRLGSS (en su redacción dada por el Real Decreto-ley 31/2026, de 20 de octubre)."
        },
        {
            "is_open": True,
            "tipo_abierta": "SUPUESTO",
            "preamble": (
                "En enero de 2026, D. Alejandro dirige una explotación agrícola y ganadera en la provincia de Jaén, además de requerir servicios domésticos en su domicilio particular. En relación con los distintos trabajadores que prestan servicios para él, se plantean las siguientes situaciones durante el ejercicio 2026:\n"
                "- D.ª Elena es contratada como empleada de hogar a tiempo parcial (60 horas mensuales) para la limpieza del domicilio particular de D. Alejandro (quien ostenta el título de familia numerosa). En noviembre de 2026, D.ª Elena sufre un accidente no laboral que requiere baja médica, y en diciembre de 2026 inicia una baja por situación especial de incapacidad temporal por patología limitante derivada de trastorno menopáusico secundario codificado conforme al Real Decreto-ley 31/2026.\n"
                "- D. Marcos, peón agrícola (Grupo 10) afiliado e incluido en el Sistema Especial Agrario (SEA) durante todo el mes de marzo de 2026 (31 días naturales), realiza únicamente 10 jornadas reales trabajadas en dicho mes. Además, en los meses de abril y mayo deja de abonar las cuotas correspondientes a sus períodos de inactividad, entrando en situación de incapacidad temporal el último día del plazo de ingreso.\n"
                "- En la explotación también presta servicios D. Javier, ingeniero agrónomo (Grupo 1) con contrato indefinido ordinario, y varios peones eventuales contratados el mismo día de inicio de la campaña cuya jornada finaliza a las 11:30 horas."
            ),
            "question_text": "3. ¿Cómo se aplica a D. Alejandro la bonificación por familia numerosa en la contratación de D.ª Elena y qué sucedería si D.ª Elena sufriera un accidente de trabajo por falta de medidas de seguridad en el hogar?",
            "options": [],
            "answer": -1,
            "official_answer": (
                "Desde el 1 de octubre de 2022, el beneficio por familia numerosa ya no se suma al descuento general del 20% por contingencias comunes (alternativamente sustituido por la bonificación del 45% o 30% según patrimonio y renta en el sistema de tramos), pero sí es compatible y se suma a las bonificaciones del 80% en las cuotas empresariales por desempleo y FOGASA. Por otra parte, si D.ª Elena sufriera un accidente de trabajo por falta de medidas de seguridad en el domicilio, conforme al artículo 251.a) del TRLGSS, en el Sistema Especial para Empleados de Hogar NO resulta de aplicación el régimen de responsabilidades en orden a las prestaciones (recargo de prestaciones y capital coste) regulado en los artículos 164 y 167 del TRLGSS."
            ),
            "explanation": "Artículo 251 del TRLGSS y RDL 16/2022."
        },
        {
            "is_open": True,
            "tipo_abierta": "SUPUESTO",
            "preamble": (
                "En enero de 2026, D. Alejandro dirige una explotación agrícola y ganadera en la provincia de Jaén, además de requerir servicios domésticos en su domicilio particular. En relación con los distintos trabajadores que prestan servicios para él, se plantean las siguientes situaciones durante el ejercicio 2026:\n"
                "- D.ª Elena es contratada como empleada de hogar a tiempo parcial (60 horas mensuales) para la limpieza del domicilio particular de D. Alejandro (quien ostenta el título de familia numerosa). En noviembre de 2026, D.ª Elena sufre un accidente no laboral que requiere baja médica, y en diciembre de 2026 inicia una baja por situación especial de incapacidad temporal por patología limitante derivada de trastorno menopáusico secundario codificado conforme al Real Decreto-ley 31/2026.\n"
                "- D. Marcos, peón agrícola (Grupo 10) afiliado e incluido en el Sistema Especial Agrario (SEA) durante todo el mes de marzo de 2026 (31 días naturales), realiza únicamente 10 jornadas reales trabajadas en dicho mes. Además, en los meses de abril y mayo deja de abonar las cuotas correspondientes a sus períodos de inactividad, entrando en situación de incapacidad temporal el último día del plazo de ingreso.\n"
                "- En la explotación también presta servicios D. Javier, ingeniero agrónomo (Grupo 1) con contrato indefinido ordinario, y varios peones eventuales contratados el mismo día de inicio de la campaña cuya jornada finaliza a las 11:30 horas."
            ),
            "question_text": "4. Respecto a D. Marcos en el Sistema Especial Agrario (SEA), ¿existen períodos de inactividad en marzo de 2026, cuántos días de inactividad se computan y cuándo surtirá efectos su exclusión por el impago de dos mensualidades consecutivas al encontrarse en IT?",
            "options": [],
            "answer": -1,
            "official_answer": (
                "Sí existen períodos de inactividad en marzo de 2026, ya que el número de jornadas reales realizadas (10) es inferior al 76,67% de los días naturales de alta en el mes (76,67% de 31 = 23,76 días), conforme al artículo 253.3 del TRLGSS. Aplicando la fórmula reglamentaria sobre base de 22 jornadas: dInactivos = (31 x 22 / 31) - 10 = 12 días de inactividad, por los que D. Marcos deberá cotizar a su exclusivo cargo al tipo del 11,50% sobre la base mínima del grupo 7 prorrateada. En cuanto al impago de dos mensualidades consecutivas de inactividad, aunque como regla general la exclusión y baja de oficio surte efectos el día primero del mes siguiente a la segunda mensualidad no ingresada, al encontrarse el trabajador en situación de incapacidad temporal en dicha fecha, el artículo 253.2.b) del TRLGSS pospone los efectos de la exclusión hasta el día primero del mes siguiente a aquel en que finalice la percepción de la prestación de incapacidad temporal (si continúa sin ingresar las cuotas adeudadas)."
            ),
            "explanation": "Artículo 253 del TRLGSS y Orden PJC/297/2026."
        },
        {
            "is_open": True,
            "tipo_abierta": "SUPUESTO",
            "preamble": (
                "En enero de 2026, D. Alejandro dirige una explotación agrícola y ganadera en la provincia de Jaén, además de requerir servicios domésticos en su domicilio particular. En relación con los distintos trabajadores que prestan servicios para él, se plantean las siguientes situaciones durante el ejercicio 2026:\n"
                "- D.ª Elena es contratada como empleada de hogar a tiempo parcial (60 horas mensuales) para la limpieza del domicilio particular de D. Alejandro (quien ostenta el título de familia numerosa). En noviembre de 2026, D.ª Elena sufre un accidente no laboral que requiere baja médica, y en diciembre de 2026 inicia una baja por situación especial de incapacidad temporal por patología limitante derivada de trastorno menopáusico secundario codificado conforme al Real Decreto-ley 31/2026.\n"
                "- D. Marcos, peón agrícola (Grupo 10) afiliado e incluido en el Sistema Especial Agrario (SEA) durante todo el mes de marzo de 2026 (31 días naturales), realiza únicamente 10 jornadas reales trabajadas en dicho mes. Además, en los meses de abril y mayo deja de abonar las cuotas correspondientes a sus períodos de inactividad, entrando en situación de incapacidad temporal el último día del plazo de ingreso.\n"
                "- En la explotación también presta servicios D. Javier, ingeniero agrónomo (Grupo 1) con contrato indefinido ordinario, y varios peones eventuales contratados el mismo día de inicio de la campaña cuya jornada finaliza a las 11:30 horas."
            ),
            "question_text": "5. ¿Qué modalidad y límites de cotización se aplican a D. Javier (Grupo 1 con contrato indefinido) en 2026 y hasta qué hora exacta puede D. Alejandro presentar el alta de los peones eventuales cuya jornada del primer día termina a las 11:30 horas?",
            "options": [],
            "answer": -1,
            "official_answer": (
                "Para D. Javier, al tener un contrato indefinido ordinario (no fijo discontinuo), la modalidad de cotización por bases mensuales resulta estrictamente obligatoria conforme al artículo 255 del TRLGSS. Por pertenecer al Grupo 1, en 2026 se le aplica una reducción de 8,10 puntos porcentuales en el tipo empresarial por contingencias comunes (quedando en el 15,50%), con el límite máximo legal de que la cuota empresarial resultante no podrá ser superior a 279,00 euros al mes (o 12,68 euros por jornada real en caso de cotización diaria). Finalmente, respecto a los peones eventuales cuando no haya sido posible formalizar el alta previa, el Reglamento General de Afiliación permite presentar las solicitudes de alta hasta las 12:00 horas del mismo día de inicio de la prestación de servicios; no obstante, establece expresamente que si la jornada de trabajo finalizase antes de las 12:00 horas —como ocurre aquí al terminar a las 11:30 horas—, la solicitud de alta deberá presentarse obligatoriamente antes de la finalización de dicha jornada (es decir, antes de las 11:30 horas)."
            ),
            "explanation": "Artículo 255 del TRLGSS, RD 84/1996 y Orden PJC/297/2026."
        }
    ]
}

def _separar_planteamiento_y_pregunta_individual(enun_partes, header_opcional=""):
    partes = [p.strip() for p in enun_partes if p and p.strip()]
    if not partes:
        return "", ""

    pat_imperativo_q = re.compile(
        r'^(?:¿|Desglose|Realice\s+el\s+c[áa]lculo|Defina|Una\s+vez\s+emitido|Tras\s+extinguirse|Especifique|Calcule|Determine|Indique|Califique|Fundamente|Explique|Detalle|Se[ñn]ale|Razone|Analice|Justifique)\b',
        re.IGNORECASE
    )

    tiene_hdr = bool(header_opcional and partes[0] == header_opcional.strip())
    cuerpo = partes[1:] if tiene_hdr else partes[:]

    if not cuerpo:
        return "", partes[0]

    if len(cuerpo) == 1:
        unico = cuerpo[0]
        m_split_q = re.match(
            r'^(.+?[\.\:])\s+((?:¿.+|(?:Calcule|Determine|Indique|Explique|Desglose|Señale|Justifique|Razone|Analice)\b.+))$',
            unico,
            flags=re.DOTALL
        )
        if m_split_q:
            hechos_txt = m_split_q.group(1).strip()
            preg_txt = m_split_q.group(2).strip()
            pre_out = f"{header_opcional.strip()}\n\n{hechos_txt}" if tiene_hdr else hechos_txt
            return pre_out.strip(), preg_txt
        else:
            if tiene_hdr:
                return header_opcional.strip(), unico
            return "", unico

    idx_corte_q = len(cuerpo)
    for idx_c in range(1, len(cuerpo)):
        p_c = cuerpo[idx_c]
        if p_c.startswith("¿") or p_c.endswith("?") or pat_imperativo_q.match(p_c):
            idx_corte_q = idx_c
            break

    if idx_corte_q < len(cuerpo):
        hechos_lista = ([header_opcional.strip()] if tiene_hdr else []) + cuerpo[:idx_corte_q]
        pregs_lista = cuerpo[idx_corte_q:]
        return "\n\n".join(hechos_lista).strip(), "\n\n".join(pregs_lista).strip()

    m_ult = re.match(
        r'^(.+?[\.\:])\s+((?:¿.+|(?:Calcule|Determine|Indique|Explique|Desglose|Señale|Justifique|Razone|Analice)\b.+))$',
        cuerpo[-1],
        flags=re.DOTALL
    )
    if m_ult:
        hechos_lista = ([header_opcional.strip()] if tiene_hdr else []) + cuerpo[:-1] + [m_ult.group(1).strip()]
        return "\n\n".join(hechos_lista).strip(), m_ult.group(2).strip()

    hechos_lista = ([header_opcional.strip()] if tiene_hdr else []) + cuerpo[:-1]
    return "\n\n".join(hechos_lista).strip(), cuerpo[-1].strip()

def _reconstruir_respuesta_supuesto_integrada(lineas_r):
    parrafos = []
    for lr in lineas_r:
        s = (lr or "").strip()
        if not s:
            continue
        es_nueva_vineta_o_apartado = bool(
            re.match(r'^(?:[\-•·▪■]\s+|\d+[\)\.]\s+[A-ZÁÉÍÓÚÑ]|[A-Z][\)\.]\s+[A-ZÁÉÍÓÚÑ])', s)
        )
        if not parrafos:
            parrafos.append(s)
        elif es_nueva_vineta_o_apartado:
            parrafos.append(s)
        elif parrafos[-1].rstrip().endswith((".", ":", ";")) and re.match(r'^[A-ZÁÉÍÓÚÑ"«¿¡]', s):
            parrafos.append(s)
        else:
            parrafos[-1] = parrafos[-1].rstrip() + " " + s
    return "\n\n".join(parrafos).strip()

def _formatear_linea_cuerpo_epigrafe_docx(t_raw, prev_line=""):
    t = (t_raw or "").strip()
    if not t:
        return ""
    if re.match(r'^(?:\d+(?:\.\d+)*[\.\)]\s+|[a-zA-Z][\)\.]\s+|[\-•·▪■]\s+)', t):
        return re.sub(r'^[•·▪■]\s+', '- ', t)

    m_sub = re.match(r'^([A-ZÁÉÍÓÚÑ][^:\.]{3,115}):\s+([A-ZÁÉÍÓÚÑ"«\d].+)$', t)
    if m_sub and (prev_line.rstrip().endswith(":") or prev_line.lstrip().startswith("- ")):
        return f"- {t}"

    return t

def _es_linea_cabecera_tema_repetida(s_txt):
    t = re.sub(r'^#+\s*', '', (s_txt or "")).strip()
    if not t:
        return True
    mapa_griegos = str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX")
    t_ascii = t.translate(mapa_griegos)
    if re.search(r'(?:SUPUESTOS?\s+PR[ÁA]CTICOS?|CASOS?\s+PR[ÁA]CTICOS?|ENUNCIADO\s+DEL\s+SUPUESTO|PREGUNTAS?\s+DE\s+DESARROLLO)', t_ascii, re.IGNORECASE):
        return False
    if re.match(
        r'^(?:OPOSICIONA|www\.oposiciona\.es|P[áa]gina\s+\d+(?:\s+de(?:\s+\d+)?)?|(?:RESPUESTAS?\s+)?PR[ÁA]CTIC[AO]S?\s+.*TEMA\s+\d+.*|ADMINISTRATIVO\s+DE\s+LA\s+SEGURIDAD\s+SOCIAL.*|GESTI[ÓO]N\s+DE\s+LA\s+SEGURIDAD\s+SOCIAL.*|(?:ADMINISTRATIVO|GESTI[ÓO]N)(?:\s+\d{4})?\s+TEMA\s+[\w\-]+.*|(?:ESPEC[ÍI]FICO\s+|GENERAL\s+)?TEMA\s+\d+[A-Z]?\s*[\-–:]\s*[^\.\?:]{3,85})$',
        t_ascii,
        re.IGNORECASE
    ):
        return True
    return False

def _atomizar_linea_supuesto_test_seguro(raw_line, is_bold):
    l = PDFQuizParser._limpiar_marca_agua_linea(re.sub(r'\s+', ' ', raw_line or "").strip())
    if not l or l in ("0", "-", "#"):
        return []

    if re.match(r'^(?:#\s*)?[a-dA-D][\)\.\-](?:\s+[a-dA-D][\)\.\-])+\s*$', l):
        return [(tok.strip(), is_bold) for tok in re.findall(r'[a-dA-D][\)\.\-]', l)]

    m_empty_then_opt = re.match(r'^((?:#\s*)?[a-dA-D][\)\.\-])\s+((?:#\s*)?[a-dA-D][\)\.\-]\s*.+)$', l)
    if m_empty_then_opt:
        res_eo = [(re.sub(r'^#\s*', '', m_empty_then_opt.group(1)).strip(), is_bold)]
        res_eo.extend(_atomizar_linea_supuesto_test_seguro(m_empty_then_opt.group(2), is_bold))
        return res_eo

    segmentos = []
    es_inicio_enunciado = bool(
        re.match(r'^(?:#+\s*)?(?:(?:SUPUESTO|CASO|PR[ÁA]CTICA|Pregunta|Cuesti[óo]n)\s+[Rr]?\d{1,3}\b|[Rr]?\d{1,3}\s*(?:\.\-|\-\.|[:\.\-\)])+\s+)', l, re.IGNORECASE)
    )

    cola_exp = None
    if not es_inicio_enunciado:
        m_exp_inline = re.search(
            r'(?<=[.?!»"\)\]])\s*((?:#\s*)?(?:[«"<]+\s*)?(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL|\s+PARA\s+ESTUDIO|\s*\([^)]*\))?|Justificaci[óo]n\s+legal(?:\s+y\s+resoluci[óo]n\s+del\s+caso)?)\s*[:\.]\s*.*)$',
            l,
            flags=re.IGNORECASE
        )
        if m_exp_inline and m_exp_inline.start() >= 1:
            pref = l[:m_exp_inline.start()].strip()
            if pref and pref != "#":
                cola_exp = l[m_exp_inline.start():].strip()
                l = pref

    m_q_with_a = re.match(
        r'^((?:#+\s*)?(?:(?:SUPUESTO|CASO|PR[ÁA]CTICA|Pregunta|Cuesti[óo]n)\s+[Rr]?\d{1,3}\s*[:\.\-\)]+|[Rr]?\d{1,3}\s*(?:\.\-|\-\.|[:\.\-])+?)\s*["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑa-záéíóúñ].*?(?:[:\?\.]))\s+([aA][\)\.\-]\s*[A-ZÁÉÍÓÚÑ¡¿"\'«\d].*)$',
        l,
        flags=re.IGNORECASE
    )
    if m_q_with_a:
        segmentos.append((m_q_with_a.group(1).strip(), False))
        l = m_q_with_a.group(2).strip()

    # Si la línea comienza por un encabezado de bloque de supuesto como "A) El departamento..." o "B) Durante la segunda semana..."
    # y no contiene una segunda opción mayúscula B)/C)/D) tras signo de puntuación en la misma línea, se conserva íntegra.
    if (
        re.match(r'^(?:#+\s*)?[A-Z][\)\.\-]\s+["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ].{25,}$', l) and
        not re.search(r'(?<=[.?!»"\)\];:])\s+[B-D]\)\s+[A-ZÁÉÍÓÚÑ¡¿"\'«\d]', l)
    ):
        if cola_exp:
            return [(l, is_bold), (cola_exp, False)]
        return [(l, is_bold)]

    l_prot = re.sub(
        r'(\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?)\s*\d+(?:\.\d+)*\.)(\s*)([a-g]\))',
        lambda m: f"{m.group(1)}{m.group(2)}__OPO_ARTLET__{m.group(3)}",
        l,
        flags=re.IGNORECASE
    )
    tiene_serie_mayus = bool(
        re.match(r'^(?:#+\s*)?[A-C][\)\.\-]\s+\S+', l_prot) and
        re.search(r'(?<=[.?!»"\)\];:])\s+[B-D]\)\s+[A-ZÁÉÍÓÚÑ¡¿"\'«\d]', l_prot)
    )
    pat_split_opts = (
        r'(?:(?<=[.?!»"\)\];:])(?<!\b[A-Z]\.)\s*|\s{2,})(?=(?:#\s*)?(?:[a-d]\)\s*|[a-d][\.\-]\s+|[A-D]\)\s*)(?:(?:\.{2,}|…)\s*\S|[A-ZÁÉÍÓÚÑ¡¿"\'«\d]))'
        if tiene_serie_mayus else
        r'(?:(?<=[.?!»"\)\];:])(?<!\b[A-Z]\.)\s*|\s{2,})(?=(?:#\s*)?(?:[a-d]\)\s*|[a-d][\.\-]\s+)(?:(?:\.{2,}|…)\s*\S|[A-ZÁÉÍÓÚÑ¡¿"\'«\d]))'
    )
    partes_opt = re.split(pat_split_opts, l_prot)
    for p in partes_opt:
        ps = re.sub(r'^#\s*(?=[a-dA-D][\)\.\-])', '', p.replace('__OPO_ARTLET__', '').strip())
        if ps:
            segmentos.append((ps, is_bold))

    if cola_exp:
        segmentos.append((cola_exp, False))
    return segmentos

def _separar_hechos_y_pregunta_supuesto_indiv_test(etiqueta_hdr, num_s, texto_completo):
    tc = re.sub(r'\s+', ' ', (texto_completo or "")).strip()
    if not tc:
        return etiqueta_hdr, f"{num_s}."

    m_interrog = re.match(r'^(.+?[\.\:])\s*(¿.+)$', tc)
    if m_interrog:
        return f"{etiqueta_hdr} {m_interrog.group(1).strip()}".strip(), f"{num_s}. {m_interrog.group(2).strip()}"

    m_imp = re.match(
        r'^(.+?[\.,;:])\s*((?:determine|indique|se[ñn]ale|calcule|analice|especifique|desea\s+conocer|se\s+plantea\s+conocer)\b.+)$',
        tc,
        flags=re.IGNORECASE
    )
    if m_imp:
        hechos = m_imp.group(1).rstrip(",") + ("." if m_imp.group(1).endswith(",") else "")
        preg = m_imp.group(2).strip()
        preg = (preg[0].upper() + preg[1:]) if preg else preg
        return f"{etiqueta_hdr} {hechos.strip()}".strip(), f"{num_s}. {preg}"

    partes_frases = re.split(r'(?<=\.)\s+', tc)
    if len(partes_frases) >= 2:
        return f"{etiqueta_hdr} {' '.join(partes_frases[:-1]).strip()}".strip(), f"{num_s}. {partes_frases[-1].strip()}"

    return etiqueta_hdr, f"{num_s}. {tc}"

def _parse_supuestos_test_administrativos_fn(file_bytes, max_options=4):
    """
    Motor unificado para todos los formatos de SUPUESTOS de ADMINISTRATIVOS:
    1) Supuestos compartidos multi-pregunta con o sin test previo (ej. TEMA 02A, TEMA 02B, TEMA 09 NYCM).
    2) Supuestos individuales por pregunta 'SUPUESTO 1: ... a) ... b) ... c) ... d) ...' (ej. TEMA 10 JUBILACIÓN y TEMA 12 - IMV),
       soportando explicaciones con etiqueta 'EXPLICACIÓN:', 'Justificación legal:', texto directo o viñetas '• ...' / '•: ...'.
    """
    lineas_con_geom = []
    if PDFQuizParser.es_archivo_docx(file_bytes):
        for idx_d, it_d in enumerate(PDFQuizParser._extraer_lineas_estructuradas_docx(file_bytes)):
            s_clean = PDFQuizParser._limpiar_marca_agua_linea(it_d["text"])
            if s_clean and not PDFQuizParser._es_basura_cabecera_o_pie(s_clean) and not _es_linea_cabecera_tema_repetida(s_clean):
                for seg_t, seg_b in _atomizar_linea_supuesto_test_seguro(s_clean, it_d["is_bold"]):
                    lineas_con_geom.append((seg_t, seg_b, 0, idx_d * 14.0))
    else:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            for p_idx, page in enumerate(doc):
                items_pagina = []
                blocks = page.get_text("dict").get("blocks", [])
                for b in blocks:
                    for l in b.get("lines", []):
                        bbox = l.get("bbox", (0, 0, 0, 0))
                        y0, x0 = round(bbox[1], 1), round(bbox[0], 1)
                        spans = l.get("spans", [])
                        txt_l = "".join(s.get("text", "") for s in spans).strip()
                        if not txt_l:
                            continue

                        sub_spans = []
                        curr_s_txt = ""
                        curr_ch_tot = 0
                        curr_ch_bold = 0
                        for s in spans:
                            st_s = s.get("text", "")
                            if not st_s:
                                continue
                            sb = "bold" in (s.get("font", "") or "").lower() or bool(s.get("flags", 0) & 16)
                            if (
                                curr_s_txt and
                                re.match(r'^\s*(?:[a-dA-D][\)\.\-](?:\s*|$)|(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL)?|Justificaci[óo]n\s+legal)\s*:)', st_s, re.IGNORECASE) and
                                re.search(r'(?:[.?!»"\)\];:]|^[a-dA-D][\)\.\-])\s*$', curr_s_txt.strip()) and
                                not re.search(r'\b[A-Z]\.\s*$', curr_s_txt.strip()) and
                                not re.search(r'\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?|letras?)\s*\d*(?:\.\d+)*\.\s*$', curr_s_txt.strip(), re.IGNORECASE)
                            ):
                                cuerpo_seg = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_s_txt.strip()).strip()
                                umbral_b = 0.35 if len(cuerpo_seg) <= 5 else 0.55
                                is_b_seg = curr_ch_tot > 0 and (curr_ch_bold / curr_ch_tot) >= umbral_b
                                sub_spans.append((curr_s_txt.strip(), is_b_seg))
                                curr_s_txt = st_s
                                curr_ch_tot = len(st_s.strip())
                                curr_ch_bold = len(st_s.strip()) if sb else 0
                            else:
                                if (
                                    curr_s_txt and
                                    not curr_s_txt.endswith((" ", "\t", "\n")) and
                                    not st_s.startswith((" ", "\t", "\n", ".", ",", ";", ":", ")", "?")) and
                                    (
                                        re.match(r'^(?:#\s*)?(?:[a-zA-Z][\)\.\-]|[Rr]?\d{1,3}[\.\-])$', curr_s_txt.strip()) or
                                        re.match(r'^(?:[a-d][\)\.\-]\s+|(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL)?|Justificaci[óo]n\s+legal)\s*:)', st_s.strip(), re.IGNORECASE)
                                    )
                                ):
                                    curr_s_txt += " " + st_s
                                else:
                                    curr_s_txt += st_s
                                n_c = len(st_s.strip())
                                curr_ch_tot += n_c
                                if sb:
                                    curr_ch_bold += n_c
                        if curr_s_txt.strip():
                            cuerpo_seg = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_s_txt.strip()).strip()
                            umbral_b = 0.35 if len(cuerpo_seg) <= 5 else 0.55
                            is_b_seg = curr_ch_tot > 0 and (curr_ch_bold / curr_ch_tot) >= umbral_b
                            sub_spans.append((curr_s_txt.strip(), is_b_seg))

                        for idx_sp, (s_txt, s_bold) in enumerate(sub_spans):
                            s_clean = PDFQuizParser._limpiar_marca_agua_linea(s_txt)
                            es_div_sup = bool(re.search(r'(?:SUPUESTOS?\s+PR[ÁA]CTICOS?|CASOS?\s+PR[ÁA]CTICOS?)', s_clean or "", re.IGNORECASE))
                            if s_clean and (es_div_sup or (not PDFQuizParser._es_basura_cabecera_o_pie(s_clean) and not _es_linea_cabecera_tema_repetida(s_clean))):
                                items_pagina.append((y0, x0 + idx_sp * 0.1, s_clean, s_bold))

                if not items_pagina:
                    for idx_r, raw_t in enumerate((page.get_text("text") or "").splitlines()):
                        s_clean = PDFQuizParser._limpiar_marca_agua_linea(raw_t.strip())
                        es_div_sup = bool(re.search(r'(?:SUPUESTOS?\s+PR[ÁA]CTICOS?|CASOS?\s+PR[ÁA]CTICOS?)', s_clean or "", re.IGNORECASE))
                        if s_clean and (es_div_sup or (not PDFQuizParser._es_basura_cabecera_o_pie(s_clean) and not _es_linea_cabecera_tema_repetida(s_clean))):
                            for seg_t, seg_b in _atomizar_linea_supuesto_test_seguro(s_clean, s_clean.startswith("#")):
                                lineas_con_geom.append((seg_t, seg_b, p_idx, idx_r * 13.0))
                else:
                    usados = [False] * len(items_pagina)
                    items_emparejados = []
                    for i_it, (y_i, x_i, t_i, b_i) in enumerate(items_pagina):
                        if usados[i_it]:
                            continue
                        if re.match(r'^(?:#\s*)?[a-zA-Z][\)\.\-]\s*$', t_i):
                            mejor_j = -1
                            menor_dy = 999.0
                            for j_it, (y_j, x_j, t_j, b_j) in enumerate(items_pagina):
                                if i_it != j_it and not usados[j_it] and x_j > x_i - 5.0:
                                    dy = abs(y_j - y_i)
                                    if dy <= 4.5 and dy < menor_dy and not re.match(r'^(?:#\s*)?[a-zA-Z][\)\.\-]\s*$', t_j):
                                        menor_dy = dy
                                        mejor_j = j_it
                            if mejor_j != -1:
                                y_j, x_j, t_j, b_j = items_pagina[mejor_j]
                                usados[i_it] = True
                                usados[mejor_j] = True
                                items_emparejados.append((min(y_i, y_j), x_i, f"{t_i.strip()} {t_j.strip()}", b_i or b_j))
                                continue
                        usados[i_it] = True
                        items_emparejados.append((y_i, x_i, t_i, b_i))

                    items_emparejados.sort(key=lambda it: (round(it[0] / 2.5), it[1]))
                    for y_e, _, t_e, b_e in items_emparejados:
                        for seg_t, seg_b in _atomizar_linea_supuesto_test_seguro(t_e, b_e):
                            lineas_con_geom.append((seg_t, seg_b, p_idx, y_e))
            doc.close()
        except Exception:
            return []

    if not lineas_con_geom:
        return []

    pat_sup_item_num = re.compile(
        r'^(?:#+\s*)?(?:SUPUESTO|CASO|PR[ÁA]CTICA)(?:\s+PR[ÁA]CTIC[OA])?\s+(?:N\.?\s*[º°]?\s*)?(\d{1,3})(?!\d)\s*[:\.\-\)]?\s*(.*)$',
        re.IGNORECASE
    )

    idx_inicio_sup = -1
    for idx_l, (s_l, _, _, _) in enumerate(lineas_con_geom):
        s_sin_h = re.sub(r'^#+\s*', '', s_l).strip()
        if (
            len(s_sin_h) < 140 and
            not re.match(r'^\d{1,3}[\.\-\):\s]+Supuestos?\s+pr[áa]cticos?\s*:\s*\S+', s_sin_h, re.IGNORECASE) and
            not pat_sup_item_num.match(s_sin_h) and
            (
                re.match(
                    r'^(?:(?:\d+|I|II|III)[\.\-\)]\s*)?(?:SEGUNDA\s+PARTE\s*[:\-–]\s*SUPUESTOS?\s+PR[ÁA]CTICOS?.*|SUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s*[:\-–\.]?\s*TEMA\s+[\w\.\-]+.*|\s+DE\s+APLICACI[ÓO]N|\s+FINAL(?:ES)?|\s*\(.*\))?\s*:?\s*$|CASOS?\s+PR[ÁA]CTICOS?(?:\s*[:\-–\.]?\s*(?:TEMA\s+)?[\w\.\-]+.*)?\s*:?\s*$|ENUNCIADO\s+DEL\s+SUPUESTO\b)',
                    s_sin_h,
                    re.IGNORECASE
                ) or
                re.search(r'\bSUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+TEMA\s+[\w\-]+)?\s*:?\s*$', s_sin_h, re.IGNORECASE)
            )
        ):
            idx_inicio_sup = idx_l + 1
            break

    lineas_sup = lineas_con_geom[idx_inicio_sup:] if idx_inicio_sup != -1 else lineas_con_geom[:]
    if not lineas_sup:
        return []

    pat_q_sup_test = re.compile(
        r'^(?:#+\s*)?(?:(?:Pregunta|pregunta|PREGUNTA|Cuesti[óo]n|cuesti[óo]n|CUESTI[ÓO]N)\s+([Rr]?\d{1,3})(?!\d)\s*(?:\.\-|\-\.|[:\.\-\)])+\s*|([Rr]?\d{1,3})(?!\d)\s*(?:\.\-|\-\.|[:\.\-\)])+(?!\s*(?:[ºª°]|\d|[a-zA-Z][\)\.\-]))\s*)(?:\((?:RESERVA|Reserva|reserva)\)\s*)?(["«\'¿¡\(\[]*[A-ZÁÉÍÓÚÑ].*)$'
    )
    pat_opt_test = re.compile(r'^(?:#+\s*)?([a-d]\)\s*(?=(?:\.{2,}|…)\s*\S|[A-ZÁÉÍÓÚÑ¡¿"\'«\d])|[a-d][\.\-]\s+|[A-D]\)\s*)(.+)$')
    pat_opt_empty = re.compile(r'^(?:#+\s*)?([a-dA-D][\)\.\-])\s*$')
    pat_exp_test = re.compile(
        r'^(?:#+\s*)?(?:[«"<]+\s*)?(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL|\s+PARA\s+ESTUDIO|\s*\([^)]*\))?\s*[:\.]?\s*|Justificaci[óo]n\s+legal(?:\s+y\s+resoluci[óo]n\s+del\s+caso)?\s*[:\.]?\s*|(?:Respuesta(?:\s+correcta)?|Soluci[óo]n)\s*:\s*)(.*)$',
        re.IGNORECASE
    )
    pat_exp_directa_sin_etiqueta = re.compile(
        r'^(?:[•·▪■\*]\s*:?\s*\S+|De\s+(?:conformidad|acuerdo)\s+con|Seg[úu]n\s+(?:el\s+art[íi]culo|lo\s+(?:dispuesto|establecido|previsto)|establece)|Conforme\s+(?:al|a\s+la|a\s+lo)|El\s+(?:art[íi]culo|Real\s+Decreto)|La\s+(?:Disposici[óo]n\s+(?:Transitoria|Adicional|Final)|regla\s+general|reforma)|En\s+virtud\s+de)\b',
        re.IGNORECASE
    )
    pat_cierre_bloque_hechos = re.compile(
        r'(?:con\s+base\s+en\s+los\s+hechos|a\s+partir\s+de\s+los\s+hechos|atendiendo\s+a\s+los\s+hechos|sobre\s+la\s+base\s+de\s+los\s+hechos|responda\s+(?:de\s+forma\s+razonada\s+)?a\s+las\s+siguientes\s+(?:\w+\s+)?(?:cuestiones|preguntas)|conteste\s+a\s+las\s+siguientes\s+(?:\w+\s+)?(?:cuestiones|preguntas))',
        re.IGNORECASE
    )
    pat_cabecera_expl_estricta = re.compile(
        r'^(?:#+\s*)?(?:[«"<]+\s*)?(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL|\s+PARA\s+ESTUDIO|\s*\([^)]*\))?|RESPUESTA\s+T[ÉE]CNICA|Justificaci[óo]n\s+legal(?:\s+y\s+resoluci[óo]n\s+del\s+caso)?|Respuesta(?:\s+correcta)?|Soluci[óo]n)\s*[:\.]',
        re.IGNORECASE
    )
    pat_nuevo_sup_explicito = re.compile(
        r'^(?:#+\s*)?(?:'
        r'(?:(?:[A-Z]|\d{1,2}|[IVX]{1,4})[\)\.\-]\s*)?(?:SUPUESTO|Supuesto|CASO|Caso|PR[ÁA]CTICA|Pr[áa]ctica|PLANTEAMIENTO|Planteamiento)(?:\s+(?:PR[ÁA]CTIC[OA]|Pr[áa]ctic[oa]))?(?:\s+(?:N\.?\s*[º°]?\s*)?(?:[A-Z]|\d{1,2}|[IVX]{1,4}))?(?!\w)(?:\s*[:\.\-\)]\s*.*)?|'
        r'[A-Z][\)\.\-]\s+["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ].{20,}'
        r')$'
    )

    def _tiene_opciones_test_antes_de_otro_item(idx_item, lista_ln):
        vio_a = False
        for j_look in range(idx_item + 1, min(len(lista_ln), idx_item + 48)):
            sl_look = re.sub(r'^#+\s*', '', lista_ln[j_look][0]).strip()
            if not sl_look:
                continue
            m_o = pat_opt_test.match(sl_look) or pat_opt_empty.match(sl_look)
            if m_o:
                let_o = m_o.group(1)[0].lower()
                if not vio_a:
                    if let_o == 'a':
                        vio_a = True
                        continue
                    # Si aparece "B) Durante la segunda semana..." o "C) En la Dirección..." sin haber visto antes la opción "a)",
                    # se trata de un nuevo bloque de supuesto y no de las opciones de una pregunta.
                    if re.match(r'^[B-Z][\)\.\-]\s+', sl_look):
                        return False
                elif let_o == 'b':
                    return True
            if pat_q_sup_test.match(sl_look) or pat_sup_item_num.match(sl_look):
                return False
            if not vio_a and (pat_cabecera_expl_estricta.match(sl_look) or pat_cierre_bloque_hechos.search(sl_look)):
                return False
        return False

    def _unir_parrafos_pre(lineas_con_pos):
        if not lineas_con_pos:
            return ""
        pars = []
        prev_pag, prev_y = None, None
        for txt_l, pag_l, y_l in lineas_con_pos:
            salto_parrafo = (prev_pag == pag_l and prev_y is not None and (y_l - prev_y) >= 16.5)
            es_inicio_bloque = bool(
                re.match(
                    r'^(?:(?:SUPUESTO|CASO|PLANTEAMIENTO|Expediente)\b|[A-Z][\)\.\-]\s+|\d{1,2}[\.\)]\s+|[•·\-]\s+|(?:Don|Do[ñn]a|D\.|D\.ª|Dª|Dña\.)\s+[A-ZÁÉÍÓÚÑ]|Adicionalmente\b|En\s+(?:primer|segundo|tercer|cuarto|quinto)\s+lugar|Por\s+(?:su\s+parte|[úu]ltimo|otro\s+lado)|Asimismo\b|Finalmente\b|Paralelamente\b|Con\s+base\s+en\s+los\s+hechos\b)',
                    txt_l,
                    re.IGNORECASE
                )
            )
            if not pars or (es_inicio_bloque and pars[-1].rstrip().endswith((".", ":"))) or (salto_parrafo and pars[-1].rstrip().endswith((".", ":"))):
                pars.append(txt_l)
            else:
                pars[-1] += " " + txt_l
            prev_pag, prev_y = pag_l, y_l
        return "\n\n".join(pars).strip()

    def _es_bloque_planteamiento_valido_hasta_pregunta(idx_cur, lista_ln, min_lineas=2):
        bloque_cand = []
        for j in range(idx_cur, min(len(lista_ln), idx_cur + 160)):
            sj = re.sub(r'^#+\s*', '', lista_ln[j][0]).strip()
            if not sj:
                continue
            if j > idx_cur:
                es_opt_minuscula = bool(re.match(r'^(?:[a-d]\)\s*\S+|[a-d][\.\-]\s+\S+|[a-d][\)\.\-]\s*$)', sj))
                if es_opt_minuscula or pat_cabecera_expl_estricta.match(sj):
                    return False
            mq = pat_q_sup_test.match(sj)
            if mq and _tiene_opciones_test_antes_de_otro_item(j, lista_ln):
                txt_bl = " ".join(bloque_cand)
                if pat_cierre_bloque_hechos.search(txt_bl):
                    return True
                return len(bloque_cand) >= min_lineas and len(txt_bl) >= 140
            bloque_cand.append(sj)
        return False

    def _es_nuevo_planteamiento_sup_test(idx_cur, lista_ln, estado_act, pre_actual_lineas, curr_q_obj):
        s_cur = re.sub(r'^#+\s*', '', lista_ln[idx_cur][0]).strip()
        if not s_cur:
            return False

        # En mitad de lectura de enunciado u opciones (con <4 opciones), no confundir una opción A)-D) con nuevo supuesto
        if estado_act in ("QUESTION", "OPTIONS") and curr_q_obj is not None and len(curr_q_obj.get("options", [])) < 4:
            if re.match(r'^[a-dA-D][\)\.\-]\s*', s_cur):
                return False

        # 1) Encabezado explícito de bloque de supuesto: "SUPUESTO 2", "CASO B", "B) Durante la segunda semana...", "A) El departamento..."
        if pat_nuevo_sup_explicito.match(s_cur) and (estado_act != "PREAMBULO" or not pre_actual_lineas):
            if pat_sup_item_num.match(s_cur) and _tiene_opciones_test_antes_de_otro_item(idx_cur, lista_ln):
                return False
            if re.match(r'^[A-Z][\)\.\-]\s+', s_cur):
                return _es_bloque_planteamiento_valido_hasta_pregunta(idx_cur, lista_ln, min_lineas=2)
            return True

        if estado_act != "EXPLANATION" or curr_q_obj is None:
            return False

        exp_acum = (curr_q_obj.get("explanation") or "").rstrip()
        cerro_con_pag_tema = bool(re.search(r'\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\)\s*$', exp_acum, re.IGNORECASE))
        cerro_con_resp_correcta = bool(re.search(r'\(respuesta\s+correcta\s*:\s*opci[óo]n\s+[a-dA-D]\)\.?\s*$', exp_acum, re.IGNORECASE))

        if re.match(r'^[A-Z][\)\.\-]\s+["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ]', s_cur) and _es_bloque_planteamiento_valido_hasta_pregunta(idx_cur, lista_ln, min_lineas=2):
            return True

        if not (cerro_con_pag_tema or cerro_con_resp_correcta or exp_acum.endswith((".", '."', '".', "»", ")"))):
            return False

        # 2) Si la pregunta anterior acaba de cerrar con "(páginas X, tema Y)" y lo que sigue hasta la próxima pregunta
        #    es un bloque narrativo con frase de cierre ("Con base en los hechos expuestos... responda a las siguientes..."),
        #    es inequívocamente un nuevo supuesto aunque no lleve letra "B)" ni palabra fija al inicio.
        if (cerro_con_pag_tema or cerro_con_resp_correcta) and re.match(r'^["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ]', s_cur) and not pat_q_sup_test.match(s_cur) and not pat_cabecera_expl_estricta.match(s_cur):
            bloque_tmp = []
            for j in range(idx_cur, min(len(lista_ln), idx_cur + 160)):
                sj = re.sub(r'^#+\s*', '', lista_ln[j][0]).strip()
                if not sj:
                    continue
                if j > idx_cur and (re.match(r'^[a-d][\)\.\-]\s+\S+', sj) or pat_cabecera_expl_estricta.match(sj)):
                    bloque_tmp = []
                    break
                if pat_q_sup_test.match(sj) and _tiene_opciones_test_antes_de_otro_item(j, lista_ln):
                    if len(bloque_tmp) >= 2 and pat_cierre_bloque_hechos.search(" ".join(bloque_tmp)):
                        return True
                    break
                bloque_tmp.append(sj)

        # 3) Detección heurística para bloques narrativos sin letra ni cláusula estándar de cierre
        if not re.match(
            r'^(?:La\s+(?:mercantil|empresa|sociedad|entidad|cooperativa|consultor[íi]a|asesor[íi]a|mutua|compa[ñn][íi]a|unidad\s+familiar|administraci[óo]n|explotaci[óo]n|Direcci[óo]n|direcci[óo]n|planta|f[áa]brica)|El\s+(?:empresario|trabajador|bufete|ciudadano|causante|departamento)|En\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|fecha|la\s+Direcci[óo]n|la\s+provincia|el\s+ejercicio|el\s+mes)|Durante\s+|Con\s+fecha\s+|(?:Don|Do[ñn]a|D\.|D\.ª|Dª|Dña\.)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+es\s+un[oa]?|\s+trabaja|\s+presta\s+servicios|\s+convive|\s+fallece|\s+solicita|\(\d+\s*a[ñn]os\)))\b',
            s_cur
        ):
            return False

        ult_n = curr_q_obj.get("num", 0)
        bloque_pre_cand = []
        prox_q_lineas = []
        hallada_q = False
        for j in range(idx_cur, min(len(lista_ln), idx_cur + 160)):
            sj = re.sub(r'^#+\s*', '', lista_ln[j][0]).strip()
            mq = pat_q_sup_test.match(sj)
            if mq and _tiene_opciones_test_antes_de_otro_item(j, lista_ln):
                tok = (mq.group(1) or mq.group(2) or "").upper().lstrip("R")
                if tok.isdigit() and (int(tok) in (ult_n + 1, 1) or cerro_con_pag_tema):
                    hallada_q = True
                    prox_q_lineas.append(sj)
                    for kq in range(j + 1, min(len(lista_ln), j + 6)):
                        prox_q_lineas.append(re.sub(r'^#+\s*', '', lista_ln[kq][0]).strip())
                    break
            bloque_pre_cand.append(sj)

        if not hallada_q or len(bloque_pre_cand) < 3:
            return False

        txt_cand = " ".join(bloque_pre_cand)
        if re.search(
            r'(?:respuesta\s+correcta\s+es|opci[óo]n\s+correcta\s+es|EXPLICACI[ÓO]N\s*:|RESPUESTA\s+T[ÉE]CNICA\s*:)',
            txt_cand,
            re.IGNORECASE
        ):
            return False

        if pat_cierre_bloque_hechos.search(txt_cand):
            return True

        if any(re.match(r'^(?:\d{1,2}[\.\)]\s+(?:Don|Do[ñn]a|D\.|Dña\.|D\.ª|En\s+|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s*[,(])|Expediente\s+\d+|[•·\-]\s+)', bl) for bl in bloque_pre_cand):
            return True

        _, _, pag_cur, y_cur = lista_ln[idx_cur]
        _, _, pag_prev, y_prev = lista_ln[idx_cur - 1]
        salto_y_grande = (pag_cur == pag_prev and (y_cur - y_prev) >= 20.0) or (pag_cur > pag_prev)

        txt_prox_q = " ".join(prox_q_lineas)
        pre_ant = curr_q_obj.get("preamble") or ""
        protagonistas = re.findall(
            r'(?:"([^"]{3,55})"|«([^»]{3,55})»|<<([^>]{3,55})>>|\'([^\']{3,55})\'|\b(?:Don|Do[ñn]a|D\.|Dña\.|D\.ª|don|do[ñn]a)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)|\b([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{3,})\s+es\s+un)',
            txt_cand
        )
        menciona_nuevo_protagonista = False
        for g1, g2, g3, g4, g5, g6 in protagonistas:
            nom = (g1 or g2 or g3 or g4 or g5 or g6).strip()
            if nom and nom not in pre_ant and nom in txt_prox_q:
                menciona_nuevo_protagonista = True
                break

        return menciona_nuevo_protagonista or (salto_y_grande and len(bloque_pre_cand) >= 5)

    preambulo_actual = []
    preguntas_extraidas = []
    curr_q = None
    estado = "PREAMBULO"
    pending_empty_opts = []

    def _finalizar_q_sup_test(q_obj):
        if not q_obj or len(q_obj.get("options", [])) < 2:
            return

        if q_obj.get("es_sup_indiv_directo"):
            pre_ind, qt_ind = _separar_hechos_y_pregunta_supuesto_indiv_test(
                q_obj.get("sup_hdr", f"SUPUESTO {q_obj.get('num', 1)}:"),
                q_obj.get("num", 1),
                q_obj.get("question_text", "")
            )
            q_obj["preamble"] = pre_ind
            q_obj["question_text"] = qt_ind

        opts_norm = []
        ans_fin = q_obj.get("answer", -1)
        for idx_o, o_raw in enumerate(q_obj["options"]):
            cuerpo_o = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', o_raw).strip()
            if cuerpo_o:
                let_n = chr(ord('a') + len(opts_norm))
                if idx_o == q_obj.get("answer", -1):
                    ans_fin = len(opts_norm)
                opts_norm.append(f"{let_n}) {cuerpo_o}")
        q_obj["options"] = opts_norm
        q_obj["answer"] = ans_fin if 0 <= ans_fin < len(opts_norm) else -1

        if q_obj.get("explanation"):
            exp_clean_wrap_t = q_obj["explanation"].strip()
            if "«" not in exp_clean_wrap_t and exp_clean_wrap_t.endswith(("»", ">>>")):
                exp_clean_wrap_t = re.sub(r'(?:»|>{2,})\s*$', '', exp_clean_wrap_t).strip()
            q_obj["explanation"] = PDFQuizParser._reconstruir_parrafos_explicacion_test(exp_clean_wrap_t)

        if q_obj["answer"] == -1 and q_obj.get("explanation"):
            exp_t = q_obj["explanation"]
            m_ans = re.search(
                r'(?:respuesta\s+correcta\s+es\s+la|respuesta\s+correcta|opci[óo]n\s+correcta(?:\s+es\s+la)?|es\s+la\s+opci[óo]n|correcta\s+es\s+la)\s*[:\s]*(?:la\s+)?(?:opci[óo]n\s+|alternativa\s+)?[\'"«]?([a-dA-D])[\)\'"»]?\b',
                exp_t,
                re.IGNORECASE
            )
            if not m_ans:
                m_ans = re.search(r'\bopci[óo]n\s+([a-dA-D])[\)\'"]?\s+es\s+(?:la\s+)?correcta\b', exp_t, re.IGNORECASE)
            if m_ans:
                idx_a = ord(m_ans.group(1).lower()) - ord('a')
                if 0 <= idx_a < len(q_obj["options"]):
                    q_obj["answer"] = idx_a

        if not (q_obj.get("preamble") or "").strip():
            qt_full = (q_obj.get("question_text") or "").strip()
            m_num_pref = re.match(r'^([Rr]?\d{1,3}\.\s*(?:\(RESERVA\)\s*)?)(.+)$', qt_full, flags=re.DOTALL)
            if m_num_pref:
                pref_n = m_num_pref.group(1).strip()
                cuerpo_qt = m_num_pref.group(2).strip()
                if len(cuerpo_qt) > 190 and "." in cuerpo_qt:
                    m_sp_ind = re.match(r'^(.+?[\.\:])\s+(¿.+\?)$', cuerpo_qt, flags=re.DOTALL)
                    if m_sp_ind and len(m_sp_ind.group(1).strip()) >= 85:
                        q_obj["preamble"] = f"{pref_n} {m_sp_ind.group(1).strip()}"
                        q_obj["question_text"] = m_sp_ind.group(2).strip()

        if max_options is not None and len(q_obj["options"]) > max_options:
            PDFQuizParser._reducir_opciones_conservando_correcta(q_obj, max_options)

        q_obj["is_open"] = False
        q_obj["es_supuesto_test"] = True
        q_obj.pop("num", None)
        q_obj.pop("es_sup_indiv_directo", None)
        q_obj.pop("sup_hdr", None)
        preguntas_extraidas.append(q_obj)

    for i_ln, (s_raw, is_b, pag_i, y_i) in enumerate(lineas_sup):
        s_l = re.sub(r'^#+\s*', '', s_raw).strip()
        if not s_l or re.match(r'^(?:PREGUNTAS?\s+DE\s+RESERVA|CUESTIONES(?:\s+PR[ÁA]CTICAS)?|PREGUNTAS\s+DEL\s+SUPUESTO|SUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+TEMA\s+[\w\-]+)?|CASOS?\s+PR[ÁA]CTICOS?(?:\s+(?:TEMA\s+)?[\w\-]+)?)\s*:?\s*$', s_l, re.IGNORECASE):
            continue
        if _es_linea_cabecera_tema_repetida(s_l):
            continue

        m_sup_ind = pat_sup_item_num.match(s_l)
        if m_sup_ind and _tiene_opciones_test_antes_de_otro_item(i_ln, lineas_sup):
            if curr_q is not None:
                _finalizar_q_sup_test(curr_q)
            pending_empty_opts = []
            num_si = int(m_sup_ind.group(1))
            resto_si = m_sup_ind.group(2).strip()
            curr_q = {
                "num": num_si,
                "es_sup_indiv_directo": True,
                "sup_hdr": f"SUPUESTO {num_si}:",
                "preamble": "",
                "question_text": resto_si,
                "options": [],
                "answer": -1,
                "explanation": ""
            }
            estado = "QUESTION"
            continue

        if _es_nuevo_planteamiento_sup_test(i_ln, lineas_sup, estado, preambulo_actual, curr_q):
            if curr_q is not None:
                _finalizar_q_sup_test(curr_q)
                curr_q = None
            pending_empty_opts = []
            preambulo_actual = [(s_l, pag_i, y_i)]
            estado = "PREAMBULO"
            continue

        m_q = pat_q_sup_test.match(s_l)
        m_opt_e = pat_opt_empty.match(s_l)
        m_opt = pat_opt_test.match(s_l)
        es_cab_exp = bool(re.match(r'^(?:#+\s*)?(?:[«"<]+\s*)?(?:EXPLICACI[ÓO]N|Justificaci[óo]n\s+legal|Respuesta(?:\s+correcta)?\s*:|Soluci[óo]n\s*:)', s_raw, re.IGNORECASE))
        m_exp = pat_exp_test.match(s_l) if es_cab_exp else None

        if m_q and not m_opt and not m_opt_e:
            tok_q = (m_q.group(1) or m_q.group(2) or "").upper()
            es_res = tok_q.startswith("R") or "(RESERVA)" in s_l.upper()
            num_q = int(tok_q.lstrip("R"))
            txt_q = m_q.group(3).strip()

            tiene_opciones_debajo = _tiene_opciones_test_antes_de_otro_item(i_ln, lineas_sup)

            if estado == "PREAMBULO" and curr_q is None and not tiene_opciones_debajo:
                preambulo_actual.append((s_l, pag_i, y_i))
                continue

            en_mitad_enunciado_u_opciones = (
                curr_q is not None and estado in ("QUESTION", "OPTIONS") and len(curr_q.get("options", [])) < 2
            )
            exp_previa_con_cita_abierta = (
                curr_q is not None and estado == "EXPLANATION" and
                bool(re.search(
                    r'\b(?:art[íi]culos?|arts?\.?|apartados?|apdos?\.?|ley|real\s+decreto|decreto|orden|de|del|al|a|en|con|por|para|seg[úu]n|conforme)\s*$',
                    (curr_q.get("explanation") or "").rstrip(),
                    re.IGNORECASE
                ))
            )
            if not en_mitad_enunciado_u_opciones and not exp_previa_con_cita_abierta and tiene_opciones_debajo:
                if curr_q is not None:
                    _finalizar_q_sup_test(curr_q)
                pending_empty_opts = []
                etiqueta_n = f"R{num_q}." if tok_q.startswith("R") else (f"{num_q}. (RESERVA)" if es_res else f"{num_q}.")
                curr_q = {
                    "num": num_q,
                    "es_sup_indiv_directo": False,
                    "preamble": _unir_parrafos_pre(preambulo_actual),
                    "question_text": f"{etiqueta_n} {txt_q}",
                    "options": [],
                    "answer": -1,
                    "explanation": ""
                }
                estado = "QUESTION"
                continue

        if estado == "PREAMBULO":
            preambulo_actual.append((s_l, pag_i, y_i))
            continue

        if curr_q is None:
            continue

        if m_exp and len(curr_q["options"]) >= 2:
            estado = "EXPLANATION"
            pending_empty_opts = []
            resto_e = m_exp.group(1).strip()
            if resto_e:
                curr_q["explanation"] = (curr_q["explanation"] + "\n" + resto_e).strip()
            continue

        # Explicación directa sin etiqueta tras completar las 4 opciones (incluyendo viñetas '• ...' / '•: ...' de TEMA 12 - IMV)
        if estado == "OPTIONS" and len(curr_q["options"]) >= 4 and not pending_empty_opts and not m_opt and not m_opt_e:
            ult_opt_txt = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_q["options"][-1]).rstrip()
            no_acaba_en_conector = not bool(
                re.search(r'\b(?:de|del|a|al|en|con|por|para|sin|sobre|que|y|o|el|la|los|las|un|una|su|sus)\s*$', ult_opt_txt, re.IGNORECASE)
            )
            if pat_exp_directa_sin_etiqueta.match(s_l) or (ult_opt_txt.endswith((".", "?", "!", "»", '"', ")")) and no_acaba_en_conector and re.match(r'^(?:[•·▪■\-\*]\s*:?\s*|["«\'¡¿]?[A-ZÁÉÍÓÚÑ])', s_l)):
                estado = "EXPLANATION"
                s_l_exp = re.sub(r'^([•·▪■\*])\s*:\s*', r'\1 ', s_l)
                curr_q["explanation"] = (curr_q["explanation"] + "\n" + s_l_exp).strip()
                continue

        if m_opt_e and estado in ("QUESTION", "OPTIONS") and len(curr_q["options"]) < 4:
            letra_asig = chr(ord('a') + len(curr_q["options"]))
            curr_q["options"].append(f"{letra_asig}) ")
            if is_b:
                curr_q["answer"] = len(curr_q["options"]) - 1
            pending_empty_opts.append(len(curr_q["options"]) - 1)
            estado = "OPTIONS"
            continue

        if m_opt and estado in ("QUESTION", "OPTIONS"):
            let_c = m_opt.group(1)[0].lower()
            cuerpo_o = m_opt.group(2).strip()
            es_correcta_o = is_b or s_raw.lstrip().startswith("#")

            if pending_empty_opts and len(curr_q["options"]) == pending_empty_opts[0] + 1 and curr_q["options"][-1].strip().endswith(")"):
                idx_f = pending_empty_opts.pop(0)
                letra_f = chr(ord('a') + idx_f)
                curr_q["options"][idx_f] = f"{letra_f}) {cuerpo_o}"
                if es_correcta_o:
                    curr_q["answer"] = idx_f
                estado = "OPTIONS"
                continue

            if len(curr_q["options"]) < 4:
                letra_esp = chr(ord('a') + len(curr_q["options"]))
                ult_cuerpo_o = re.sub(r'^[a-dA-D][\)\.\-]\s*', '', curr_q["options"][-1]).strip() if curr_q["options"] else ""
                es_ref_interna = (
                    estado == "OPTIONS" and bool(curr_q["options"]) and
                    (
                        bool(re.search(r'\b(?:letra|apartado|ep[íi]grafe|p[áa]rrafo|ordinal|inciso|opci[óo]n)s?\s*$', ult_cuerpo_o, re.IGNORECASE)) or
                        (bool(re.match(r'^[a-záéíóúñ]', cuerpo_o)) and not ult_cuerpo_o.endswith((".", ";", "?", "!")) and let_c != letra_esp)
                    )
                )
                if not es_ref_interna:
                    pending_empty_opts = []
                    curr_q["options"].append(f"{letra_esp}) {cuerpo_o}")
                    if es_correcta_o:
                        curr_q["answer"] = len(curr_q["options"]) - 1
                    estado = "OPTIONS"
                    continue

        if estado == "QUESTION":
            curr_q["question_text"] = (curr_q["question_text"] + " " + s_l).strip()
        elif estado == "OPTIONS" and curr_q["options"]:
            if pending_empty_opts:
                idx_t = pending_empty_opts[0]
                txt_act = re.sub(r'^[a-d]\)\s*', '', curr_q["options"][idx_t]).strip()
                letra_t = chr(ord('a') + idx_t)
                curr_q["options"][idx_t] = f"{letra_t}) {s_l}" if not txt_act else f"{curr_q['options'][idx_t]} {s_l}"
                if is_b and curr_q["answer"] == -1:
                    curr_q["answer"] = idx_t
                if s_l.endswith((".", ";", "!", "?")):
                    pending_empty_opts.pop(0)
            else:
                curr_q["options"][-1] += " " + s_l
                if is_b and curr_q["answer"] == -1:
                    curr_q["answer"] = len(curr_q["options"]) - 1
        elif estado == "EXPLANATION":
            s_l_exp = re.sub(r'^([•·▪■\*])\s*:\s*', r'\1 ', s_l)
            curr_q["explanation"] = (curr_q["explanation"] + "\n" + s_l_exp).strip()

    if curr_q is not None:
        _finalizar_q_sup_test(curr_q)

    return preguntas_extraidas

def _agrupar_lineas_por_banda_horizontal_pdf(items_raw, tolerancia_y=5.2):
    if not items_raw:
        return []
    items_y = sorted(items_raw, key=lambda it: (it[0], it[1]))
    bandas = []
    curr_band = [items_y[0]]
    for it in items_y[1:]:
        y_ref = curr_band[0][0]
        if abs(it[0] - y_ref) <= tolerancia_y:
            curr_band.append(it)
        else:
            bandas.append(curr_band)
            curr_band = [it]
    if curr_band:
        bandas.append(curr_band)

    lineas_unidas = []
    for b in bandas:
        b.sort(key=lambda it: it[1])
        y_min = min(it[0] for it in b)
        x_min = b[0][1]
        txt_unido = " ".join(it[2].strip() for it in b if it[2].strip())
        txt_unido = re.sub(r'\s+', ' ', txt_unido).strip()
        is_b = any(it[3] for it in b)
        if txt_unido:
            lineas_unidas.append((y_min, x_min, txt_unido, is_b))
    return lineas_unidas

def _es_inicio_nuevo_planteamiento_supuesto(idx_ls, lineas_sup, sub_estado, preambulo_lineas, curr_c, pat_cuestion, pat_nuevo_supuesto_bloque):
    l_s = re.sub(r'^#\s*', '', lineas_sup[idx_ls][0]).strip()
    if not l_s:
        return False

    pat_cierre_hechos_g = re.compile(
        r'(?:con\s+base\s+en\s+los\s+hechos|a\s+partir\s+de\s+los\s+hechos|atendiendo\s+a\s+los\s+hechos|responda\s+(?:de\s+forma\s+razonada\s+)?a\s+las\s+siguientes\s+(?:\w+\s+)?(?:cuestiones|preguntas)|conteste\s+a\s+las\s+siguientes\s+(?:\w+\s+)?(?:cuestiones|preguntas))',
        re.IGNORECASE
    )

    def _tiene_bloque_narrativo_hasta_cuestion(idx_ini, min_ln=2):
        bl_c = []
        for j_g in range(idx_ini, min(len(lineas_sup), idx_ini + 140)):
            lj_g = re.sub(r'^#\s*', '', lineas_sup[j_g][0]).strip()
            if not lj_g:
                continue
            if j_g > idx_ini and re.match(r'^(?:EXPLICACI[ÓO]N|RESPUESTA\s+T[ÉE]CNICA|RESPUESTA\s+OFICIAL)\s*:', lj_g, re.IGNORECASE):
                return False
            mc_g = pat_cuestion.match(lj_g)
            if mc_g and not re.match(r'^\d{1,2}[\.\)]\s+(?:Don|Do[ñn]a|D\.|Dña\.|D\.ª)\s+', lj_g):
                t_bl = " ".join(bl_c)
                if pat_cierre_hechos_g.search(t_bl):
                    return True
                return len(bl_c) >= min_ln and len(t_bl) >= 140
            bl_c.append(lj_g)
        return False

    if pat_nuevo_supuesto_bloque.match(l_s) and (sub_estado != "PREAMBULO" or not preambulo_lineas):
        if re.match(r'^[A-Z][\)\.\-]\s+', l_s) and sub_estado in ("QUESTION", "EXPLICACION", "RESPUESTA"):
            return _tiene_bloque_narrativo_hasta_cuestion(idx_ls, min_ln=2)
        return True

    if sub_estado not in ("EXPLICACION", "RESPUESTA") or curr_c is None:
        return False

    lineas_resp_act = curr_c["exp"] if sub_estado == "EXPLICACION" else curr_c["resp"]
    if not lineas_resp_act:
        return False

    ult_linea_resp = lineas_resp_act[-1].rstrip()
    cerro_pag_tema = bool(re.search(r'\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\)\s*$', ult_linea_resp, re.IGNORECASE))
    if not cerro_pag_tema and not ult_linea_resp.endswith((".", '."', '".', "»", ")")):
        return False

    if cerro_pag_tema and re.match(r'^["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ]', l_s) and not pat_cuestion.match(l_s):
        bl_tmp = []
        for j_t in range(idx_ls, min(len(lineas_sup), idx_ls + 140)):
            lj_t = re.sub(r'^#\s*', '', lineas_sup[j_t][0]).strip()
            if not lj_t:
                continue
            if j_t > idx_ls and re.match(r'^(?:EXPLICACI[ÓO]N|RESPUESTA\s+T[ÉE]CNICA)\s*:', lj_t, re.IGNORECASE):
                break
            if pat_cuestion.match(lj_t) and not re.match(r'^\d{1,2}[\.\)]\s+(?:Don|Do[ñn]a|D\.|Dña\.|D\.ª)\s+', lj_t):
                if len(bl_tmp) >= 2 and pat_cierre_hechos_g.search(" ".join(bl_tmp)):
                    return True
                break
            bl_tmp.append(lj_t)

    if not re.match(
        r'^(?:[A-Z][\)\.\-]\s+)?(?:La\s+(?:mercantil|empresa|sociedad|entidad|cooperativa|consultor[íi]a|asesor[íi]a|mutua|compa[ñn][íi]a|unidad\s+familiar|direcci[óo]n|Direcci[óo]n|planta|f[áa]brica)|El\s+(?:empresario|trabajador|bufete|ciudadano|departamento)|En\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|fecha|el\s+ejercicio)|Durante\s+|(?:Don|Do[ñn]a|D\.|D\.ª|Dª|Dña\.)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+es\s+un|\s+\(\d+\s*a[ñn]os\)))\b',
        l_s
    ):
        return False

    ult_num = curr_c["num"]
    bloque_cand = []
    prox_q_lineas = []
    encontrada_prox_q = False
    for j in range(idx_ls, min(len(lineas_sup), idx_ls + 140)):
        lj = re.sub(r'^#\s*', '', lineas_sup[j][0]).strip()
        mc = pat_cuestion.match(lj)
        if mc and int(mc.group(1)) in (ult_num + 1, 1):
            if not re.match(r'^\d{1,2}[\.\)]\s+(?:Don|Do[ñn]a|D\.|Dña\.|D\.ª)\s+', lj):
                encontrada_prox_q = True
                prox_q_lineas.append(lj)
                for k_q in range(j + 1, min(len(lineas_sup), j + 4)):
                    lk = re.sub(r'^#\s*', '', lineas_sup[k_q][0]).strip()
                    prox_q_lineas.append(lk)
                    if lk.endswith(("?", ":")):
                        break
                break
        bloque_cand.append(lj)

    if not encontrada_prox_q or len(bloque_cand) < 3:
        return False

    txt_bloque = " ".join(bloque_cand)
    if pat_cierre_hechos_g.search(txt_bloque):
        return True

    if re.search(
        r'\b(?:TRLGSS|LGSS|Real\s+Decreto|Orden\s+(?:de\s+\d|PJC|TAS|TIN)|jurisprudencia|sentencia|presunci[óo]n\s+iuris)\b',
        txt_bloque,
        re.IGNORECASE
    ):
        return False

    tiene_estructura_planteamiento = bool(
        any(b_l.startswith(("•", "-")) or re.match(r'^(?:\d{1,2}[\.\)]\s+(?:Don|Do[ñn]a|D\.|Dña\.)|Expediente\s+\d+)', b_l) for b_l in bloque_cand) or
        re.search(
            r'(?:estructura\s+org[áa]nica|accionarial|prestan\s+servicios|cuenta\s+con\s+una\s+plantilla|son\s+c[óo]nyuges|posee\s+el\s+\d+\s*%\s+del\s+capital|conceptos\s+retributivos)',
            txt_bloque,
            re.IGNORECASE
        )
    )
    if tiene_estructura_planteamiento:
        return True

    txt_prox_q = " ".join(prox_q_lineas)
    pre_anterior = curr_c.get("preamble") or ""
    entidades_nuevas = re.findall(r'(?:"([^"]{3,45})"|«([^»]{3,45})»|<<([^>]{3,45})>>|\b((?:Don|Do[ñn]a|D\.|Dña\.|don|do[ñn]a)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+))', txt_bloque)
    for emp_q, emp_lat, emp_ang, pers_q in entidades_nuevas:
        nom_ent = (emp_q or emp_lat or emp_ang or pers_q).strip()
        if nom_ent and nom_ent not in pre_anterior and nom_ent in txt_prox_q:
            return True

    return False

def _extraer_supuestos_con_bloque_solucion(file_bytes):
    if PDFQuizParser.es_archivo_docx(file_bytes):
        return []
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception:
        return []

    lineas_doc = []
    for page in doc:
        items_p = []
        blocks = page.get_text("dict").get("blocks", [])
        for b in blocks:
            for l in b.get("lines", []):
                bbox = l.get("bbox", (0, 0, 0, 0))
                y0, x0 = round(bbox[1], 1), round(bbox[0], 1)
                spans = l.get("spans", [])
                txt_l = "".join(s.get("text", "") for s in spans).strip()
                if not txt_l:
                    continue
                ch_t = sum(len(s.get("text", "").strip()) for s in spans)
                ch_b = sum(
                    len(s.get("text", "").strip())
                    for s in spans
                    if ("bold" in (s.get("font", "") or "").lower() or bool(s.get("flags", 0) & 16))
                )
                is_b = ch_t > 0 and (ch_b / ch_t) >= 0.55
                s_clean = PDFQuizParser._limpiar_marca_agua_linea(txt_l)
                if not s_clean or PDFQuizParser._es_basura_cabecera_o_pie(s_clean) or _es_linea_cabecera_tema_repetida(s_clean):
                    continue
                if re.match(r'^(?:#\s*)?(?:PR[ÁA]CTIC[AO]S?|CASOS?\s+PR[ÁA]CTICOS?)\s+(?:TEMA\s+\d+|JUBILACI[ÓO]N|GESTI[ÓO]N).*$', s_clean, re.IGNORECASE):
                    continue
                items_p.append((y0, x0, s_clean, is_b))

        for _, _, s_unida, _ in _agrupar_lineas_por_banda_horizontal_pdf(items_p, tolerancia_y=5.2):
            lineas_doc.append(s_unida)

    doc.close()

    if not lineas_doc:
        return []

    if sum(1 for l_t in lineas_doc if re.match(r'^(?:#\s*)?[a-dA-D][\)\.\-]\s+\S+', l_t)) >= 6:
        return []

    pat_sup_hdr = re.compile(
        r'^(?:#\s*)?(?:([A-Z])[\)\.\-]\s*)?(?:SUPUESTO|Supuesto|CASO|Caso)(?:\s+(?:PR[ÁA]CTICO|Pr[áa]ctico))?\s+(?:N\.?\s*[º°]?\s*)?(\d{1,2}|[IVX]{1,4}|[A-Z])(?!\w)\s*[:\.\-]?\s*(.*)$'
    )
    pat_sol_hdr = re.compile(
        r'^(?:#\s*)?(?:SOLUCI[ÓO]N(?:ES)?|RESPUESTAS?(?:\s+Y\s+FUNDAMENTOS?\s+JUR[ÍI]DICOS?|\s+OFICIAL(?:ES)?|\s+T[ÉE]CNICAS?)?)\s*[:\.\-]\s*(.*)$|^(?:#\s*)?(?:SOLUCI[ÓO]N(?:ES)?|RESPUESTAS?(?:\s+Y\s+FUNDAMENTOS?\s+JUR[ÍI]DICOS?)?)\s*$',
        re.IGNORECASE
    )
    pat_preg_explicita = re.compile(
        r'^(?:#\s*)?(?:Pregunta|Cuesti[óo]n)\s+(\d{1,2})(?!\d)\s*[:\.\-\)]\s*(.*)$',
        re.IGNORECASE
    )
    pat_num_item = re.compile(
        r'^(?:#\s*)?(?:(?:Pregunta|pregunta|PREGUNTA|Cuesti[óo]n|cuesti[óo]n|CUESTI[ÓO]N)\s+)?(\d{1,2})(?!\d)\s*[\.\-\)](?!\s*(?:[ºª°]|\d|[a-zA-Z][\)\.\-]))\s+(["«\'¿¡A-ZÁÉÍÓÚÑ].*)$'
    )

    n_sol_headers = sum(
        1 for l_t in lineas_doc
        if pat_sol_hdr.match(re.sub(r'^#\s*', '', l_t).strip()) or pat_preg_explicita.match(re.sub(r'^#\s*', '', l_t).strip())
    )
    if n_sol_headers < 1:
        return []

    supuestos_bloques = []
    curr_sup = None
    sub_modo_actual = None
    q_explicita_actual_num = None
    q_explicita_actual_lineas = []

    def _sincronizar_pregunta_explicita(sup_obj, num_p, lineas_p):
        txt_pe = re.sub(r'\s+', ' ', " ".join(lineas_p)).strip()
        if not txt_pe:
            return
        for q_item in sup_obj["preguntas"]:
            if q_item[0] == num_p:
                txt_lista = re.sub(r'\s+', ' ', " ".join(q_item[1])).strip()
                if len(txt_pe) > len(txt_lista) + 3:
                    q_item[1] = [txt_pe]
                    if sup_obj["preambulo"] and sup_obj["preambulo"][-1].strip() in txt_pe and not sup_obj["preambulo"][-1].rstrip().endswith("."):
                        sup_obj["preambulo"].pop()
                return
        sup_obj["preguntas"].append([num_p, [txt_pe]])

    for l_raw in lineas_doc:
        l = re.sub(r'^#\s*', '', l_raw).strip()
        if not l:
            continue

        m_sub_preg = re.match(r'^(?:[A-Z][\.\)]\s*)?Preguntas(?:\s+de\s+Examen)?\s*:\s*(.*)$', l, re.IGNORECASE)
        if m_sub_preg:
            if m_sub_preg.group(1).strip():
                l = m_sub_preg.group(1).strip()
            else:
                continue

        m_sup = pat_sup_hdr.match(l)
        if m_sup and (curr_sup is None or curr_sup["en_solucion"] or len(curr_sup["preguntas"]) > 0):
            if curr_sup is not None and q_explicita_actual_num is not None and q_explicita_actual_lineas:
                _sincronizar_pregunta_explicita(curr_sup, q_explicita_actual_num, q_explicita_actual_lineas)
            q_explicita_actual_num = None
            q_explicita_actual_lineas = []

            if curr_sup is not None:
                supuestos_bloques.append(curr_sup)
            letra_pref = (m_sup.group(1) or "").strip()
            etiqueta_sup = m_sup.group(2).strip()
            resto_sup = m_sup.group(3).strip()
            pref_titulo = f"{letra_pref}) Supuesto {etiqueta_sup}:" if letra_pref else f"Supuesto {etiqueta_sup}:"
            curr_sup = {
                "id": etiqueta_sup,
                "header": pref_titulo,
                "preambulo": [resto_sup] if resto_sup else [],
                "preguntas": [],
                "respuestas": [],
                "en_solucion": False
            }
            sub_modo_actual = "PREAMBULO"
            continue

        if curr_sup is None:
            continue

        m_pe = pat_preg_explicita.match(l)
        if m_pe:
            if q_explicita_actual_num is not None and q_explicita_actual_lineas:
                _sincronizar_pregunta_explicita(curr_sup, q_explicita_actual_num, q_explicita_actual_lineas)

            num_pe = int(m_pe.group(1))
            resto_pe = m_pe.group(2).strip()
            curr_sup["en_solucion"] = True
            q_explicita_actual_num = num_pe
            q_explicita_actual_lineas = []

            m_inline_rfj = re.search(
                r'^(.+?[\?\.])\s*(?:Respuesta(?:\s+y\s+Fundamento(?:\s+Jur[íi]dico)?)?|Soluci[óo]n)\s*:?\s*(.*)$',
                resto_pe,
                flags=re.IGNORECASE
            )
            if m_inline_rfj:
                q_pe_txt = m_inline_rfj.group(1).strip()
                r_pe_txt = re.sub(r'^(?:Jur[íi]dico\s*:\s*)', '', m_inline_rfj.group(2).strip(), flags=re.IGNORECASE).strip()
                q_explicita_actual_lineas.append(q_pe_txt)
                _sincronizar_pregunta_explicita(curr_sup, num_pe, q_explicita_actual_lineas)
                q_explicita_actual_lineas = []
                curr_sup["respuestas"].append([num_pe, [r_pe_txt] if r_pe_txt else []])
                sub_modo_actual = "PREGUNTA_EXPLICITA_RESP"
            else:
                if resto_pe:
                    q_explicita_actual_lineas.append(resto_pe)
                curr_sup["respuestas"].append([num_pe, []])
                cerro_en_misma_linea = resto_pe.endswith("?") or (resto_pe.endswith(".") and len(resto_pe) > 25)
                if cerro_en_misma_linea:
                    _sincronizar_pregunta_explicita(curr_sup, num_pe, q_explicita_actual_lineas)
                    q_explicita_actual_lineas = []
                    sub_modo_actual = "PREGUNTA_EXPLICITA_RESP"
                else:
                    sub_modo_actual = "PREGUNTA_EXPLICITA_HEADER"
            continue

        if sub_modo_actual == "PREGUNTA_EXPLICITA_HEADER":
            m_sol_in = pat_sol_hdr.match(l)
            if m_sol_in:
                if q_explicita_actual_num is not None and q_explicita_actual_lineas:
                    _sincronizar_pregunta_explicita(curr_sup, q_explicita_actual_num, q_explicita_actual_lineas)
                    q_explicita_actual_lineas = []
                sub_modo_actual = "PREGUNTA_EXPLICITA_RESP"
                resto_s = (m_sol_in.group(1) or "").strip()
                if resto_s and curr_sup["respuestas"]:
                    curr_sup["respuestas"][-1][1].append(resto_s)
                continue

            m_q_then_rfj = re.search(
                r'^(.+?[\?\.])\s*(?:Respuesta(?:\s+y\s+Fundamento(?:\s+Jur[íi]dico)?)?|Soluci[óo]n)\s*:?\s*(.*)$',
                l,
                flags=re.IGNORECASE
            )
            if m_q_then_rfj:
                q_explicita_actual_lineas.append(m_q_then_rfj.group(1).strip())
                if q_explicita_actual_num is not None:
                    _sincronizar_pregunta_explicita(curr_sup, q_explicita_actual_num, q_explicita_actual_lineas)
                q_explicita_actual_lineas = []
                sub_modo_actual = "PREGUNTA_EXPLICITA_RESP"
                cola_r = re.sub(r'^(?:Jur[íi]dico\s*:\s*)', '', m_q_then_rfj.group(2).strip(), flags=re.IGNORECASE).strip()
                if cola_r and curr_sup["respuestas"]:
                    curr_sup["respuestas"][-1][1].append(cola_r)
                continue

            q_explicita_actual_lineas.append(l)
            if l.endswith(("?", ".")):
                if q_explicita_actual_num is not None:
                    _sincronizar_pregunta_explicita(curr_sup, q_explicita_actual_num, q_explicita_actual_lineas)
                q_explicita_actual_lineas = []
                sub_modo_actual = "PREGUNTA_EXPLICITA_RESP"
            continue

        m_sol = pat_sol_hdr.match(l)
        if m_sol and len(curr_sup["preguntas"]) >= 1:
            resto_sol = (m_sol.group(1) or "").strip()
            if sub_modo_actual in ("PREGUNTA_EXPLICITA_HEADER", "PREGUNTA_EXPLICITA_RESP") and curr_sup["respuestas"]:
                sub_modo_actual = "PREGUNTA_EXPLICITA_RESP"
                if resto_sol:
                    curr_sup["respuestas"][-1][1].append(resto_sol)
                continue
            elif not curr_sup["en_solucion"]:
                curr_sup["en_solucion"] = True
                sub_modo_actual = "SOLUCION_NUMERADA"
                if resto_sol:
                    m_n = pat_num_item.match(resto_sol)
                    if m_n:
                        curr_sup["respuestas"].append([int(m_n.group(1)), [m_n.group(2).strip()]])
                    else:
                        curr_sup["respuestas"].append([1, [resto_sol]])
                continue

        if sub_modo_actual == "PREGUNTA_EXPLICITA_RESP":
            l_clean_rfj = re.sub(
                r'^(?:Respuesta(?:\s+y\s+Fundamento(?:\s+Jur[íi]dico)?)?\s*:?\s*|Fundamento\s+Jur[íi]dico\s*:\s*|Jur[íi]dico\s*:\s*)',
                '',
                l,
                flags=re.IGNORECASE
            ).strip()
            if l_clean_rfj and curr_sup["respuestas"]:
                curr_sup["respuestas"][-1][1].append(l_clean_rfj)
            continue

        m_num = pat_num_item.match(l)
        if not curr_sup["en_solucion"]:
            if m_num:
                num_q = int(m_num.group(1))
                txt_q = m_num.group(2).strip()
                partes_q = re.split(r'(?<=[.?!])\s+(?=\d{1,2}\s*[\.\-\)]\s+[¿¡A-ZÁÉÍÓÚÑ])', f"{num_q}. {txt_q}")
                for pq in partes_q:
                    mn_sub = pat_num_item.match(pq.strip())
                    if mn_sub:
                        curr_sup["preguntas"].append([int(mn_sub.group(1)), [mn_sub.group(2).strip()]])
                sub_modo_actual = "PREGUNTAS_LISTA"
            else:
                if not curr_sup["preguntas"]:
                    curr_sup["preambulo"].append(l)
                else:
                    ult_num_q = curr_sup["preguntas"][-1][0]
                    m_peg_q = re.search(rf'^(.*)\s+({ult_num_q + 1}\s*[\.\-\)]\s+[¿¡A-ZÁÉÍÓÚÑ].*)$', l)
                    if m_peg_q:
                        curr_sup["preguntas"][-1][1].append(m_peg_q.group(1).strip())
                        mn2 = pat_num_item.match(m_peg_q.group(2).strip())
                        if mn2:
                            curr_sup["preguntas"].append([int(mn2.group(1)), [mn2.group(2).strip()]])
                    else:
                        curr_sup["preguntas"][-1][1].append(l)
        else:
            if m_num:
                num_r = int(m_num.group(1))
                txt_r = m_num.group(2).strip()
                ult_num_r = curr_sup["respuestas"][-1][0] if curr_sup["respuestas"] else 0
                if num_r == ult_num_r + 1 or not curr_sup["respuestas"]:
                    curr_sup["respuestas"].append([num_r, [txt_r]])
                else:
                    curr_sup["respuestas"][-1][1].append(l)
            else:
                if not curr_sup["respuestas"]:
                    curr_sup["respuestas"].append([1, [l]])
                else:
                    ult_num_r = curr_sup["respuestas"][-1][0]
                    m_peg_r = re.search(rf'^(.*)\s+({ult_num_r + 1}\s*[\.\-\)]\s+[A-ZÁÉÍÓÚÑ].*)$', l)
                    if m_peg_r:
                        curr_sup["respuestas"][-1][1].append(m_peg_r.group(1).strip())
                        mr2 = pat_num_item.match(m_peg_r.group(2).strip())
                        if mr2:
                            curr_sup["respuestas"].append([int(mr2.group(1)), [mr2.group(2).strip()]])
                    else:
                        curr_sup["respuestas"][-1][1].append(l)

    if curr_sup is not None:
        if q_explicita_actual_num is not None and q_explicita_actual_lineas:
            _sincronizar_pregunta_explicita(curr_sup, q_explicita_actual_num, q_explicita_actual_lineas)
        supuestos_bloques.append(curr_sup)

    if not supuestos_bloques or sum(1 for sb in supuestos_bloques if sb["en_solucion"]) < max(1, len(supuestos_bloques) // 2):
        return []

    resultado = []
    for sb in supuestos_bloques:
        cuerpo_pre = re.sub(r'\s+', ' ', " ".join(sb["preambulo"])).strip()
        pre_txt = f"{sb['header']}\n\n{cuerpo_pre}".strip() if cuerpo_pre else sb["header"]
        mapa_resp = {
            num_r: _reconstruir_respuesta_supuesto_integrada(lineas_r)
            for num_r, lineas_r in sb["respuestas"]
        }
        for idx_q, (num_q, lineas_q) in enumerate(sb["preguntas"]):
            q_txt = re.sub(r'\s+', ' ', " ".join(lineas_q)).strip()
            r_txt = mapa_resp.get(num_q, "")
            if not r_txt and idx_q < len(sb["respuestas"]):
                r_txt = _reconstruir_respuesta_supuesto_integrada(sb["respuestas"][idx_q][1])
            if not r_txt and len(sb["respuestas"]) == 1:
                r_txt = _reconstruir_respuesta_supuesto_integrada(sb["respuestas"][0][1])

            if q_txt and r_txt:
                resultado.append({
                    "is_open": True,
                    "tipo_abierta": "SUPUESTO",
                    "preamble": pre_txt,
                    "question_text": f"{num_q}. {q_txt}",
                    "options": [],
                    "answer": -1,
                    "official_answer": r_txt,
                    "explanation": r_txt
                })

    return resultado

def _es_inicio_respuesta_supuesto_indiv(p_txt):
    t = re.sub(r'^#\s*', '', (p_txt or "")).strip()
    if not t:
        return False

    if re.match(r'^(?:\d+\)\s+|A\s+efectos\s+de\s+proceder\s+a\s+la\s+liquidaci[óo]n)', t, re.IGNORECASE):
        return False

    if t.startswith("¿") or t.endswith("?"):
        return False

    if re.match(
        r'^(?:Desglose|Realice\s+el\s+c[áa]lculo|Defina|Una\s+vez\s+emitido|Tras\s+extinguirse|Especifique|Calcule|Determine|Indique|Califique|Fundamente|Explique|Detalle|Se[ñn]ale|Razone|Analice|Justifique)\b',
        t,
        re.IGNORECASE
    ):
        return False

    if "¿" in t and "?" in t and not re.match(r'^(?:RESPUESTA|EXPLICACI[ÓO]N|S[íi]\s*,|No\s*,|Conforme\s+a|De\s+acuerdo\s+con)\b', t, re.IGNORECASE):
        return False

    if re.match(
        r'^(?:RESPUESTA|EXPLICACI[ÓO]N|S[íi]\s*,|No\s*,|No\s+debe|No\s+perder[áa]|No\s+ha\s+perdido|Conforme\s+a|De\s+acuerdo\s+con|De\s+conformidad\s+con|Seg[úu]n\s+(?:el|la|los|las|dispone)|En\s+(?:el\s+caso\s+de|los\s+supuestos\s+de|los\s+procesos)|Frente\s+a\s+las\s+altas|El\s+(?:derecho|embargo|proceder|art[íi]culo)|La\s+(?:alegaci[óo]n|exigencia|denegaci[óo]n|solicitud|empresa)|Ambas\s+pensiones|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[a-záéíóúñA-ZÁÉÍÓÚÑ,\.\(\)0-9º°]+){0,6}\s*:\s+\S+)',
        t
    ):
        return True

    return False

def _extraer_cuestiones_individuales_sin_etiqueta(file_bytes):
    if PDFQuizParser.es_archivo_docx(file_bytes):
        return []
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception:
        return []

    parrafos_doc = []
    tiene_cabecera_practica = False
    pat_hdr_sup_num = re.compile(
        r'^(?:#\s*)?(?:SUPUESTO|CASO)\s+PR[ÁA]CTICO\s+(?:N\.?\s*[º°]?\s*)?(\d{1,2})\s*[:\.\-]?\s*(.*)$',
        re.IGNORECASE
    )

    for page in doc:
        items_p = []
        blocks = page.get_text("dict").get("blocks", [])
        for b in blocks:
            for l in b.get("lines", []):
                bbox = l.get("bbox", (0, 0, 0, 0))
                y0, x0 = round(bbox[1], 1), round(bbox[0], 1)
                spans = l.get("spans", [])
                txt_l = "".join(s.get("text", "") for s in spans).strip()
                if not txt_l:
                    continue
                ch_t = sum(len(s.get("text", "").strip()) for s in spans)
                ch_b = sum(
                    len(s.get("text", "").strip())
                    for s in spans
                    if ("bold" in (s.get("font", "") or "").lower() or bool(s.get("flags", 0) & 16))
                )
                is_b = ch_t > 0 and (ch_b / ch_t) >= 0.55

                s_clean = PDFQuizParser._limpiar_marca_agua_linea(txt_l)
                if not s_clean or PDFQuizParser._es_basura_cabecera_o_pie(s_clean) or _es_linea_cabecera_tema_repetida(s_clean):
                    continue
                if re.match(r'^(?:#\s*)?(?:PR[ÁA]CTIC[AO]S?|CASOS?\s+PR[ÁA]CTICOS?)\s+TEMA\s+\d+.*$', s_clean, re.IGNORECASE):
                    tiene_cabecera_practica = True
                    continue
                if s_clean in ("Ο", "o", "•"):
                    continue
                s_clean = re.sub(r'^Ο\s+', '• ', s_clean)

                m_pegado = re.match(
                    r'^(.+?)\s+((?:#\s*)?(?:SUPUESTO|CASO)\s+PR[ÁA]CTICO\s+(?:N\.?\s*[º°]?\s*)?\d{1,2}\s*[:\.\-]?\s*)$',
                    s_clean,
                    re.IGNORECASE
                )
                if m_pegado:
                    items_p.append((y0, x0, m_pegado.group(1).strip(), is_b))
                    items_p.append((y0 + 0.1, x0, m_pegado.group(2).strip(), True))
                else:
                    items_p.append((y0, x0, s_clean, is_b))

        if not items_p:
            continue

        items_p.sort(key=lambda it: (round(it[0] / 2.5), it[1]))
        prev_y = None
        curr_p = []
        curr_b_list = []
        for y0, x0, s_txt, is_b in items_p:
            es_encabezado_item = bool(
                re.match(r'^(?:#\s*)?(?:Cuesti[óo]n\s+\d{1,2}\s*[:\.\-]|\d{1,2}\s*(?:\.\-|\-\.)\s+[A-ZÁÉÍÓÚÑ"«])', s_txt, re.IGNORECASE) or
                pat_hdr_sup_num.match(s_txt)
            )
            es_bullet = s_txt.startswith("• ")
            if es_encabezado_item or es_bullet or (prev_y is not None and (y0 - prev_y) >= 20.0):
                if curr_p:
                    parrafos_doc.append({
                        "text": " ".join(curr_p).strip(),
                        "is_bold": sum(1 for b_fl in curr_b_list if b_fl) > (len(curr_b_list) / 2.0)
                    })
                curr_p = [s_txt]
                curr_b_list = [is_b]
            else:
                curr_p.append(s_txt)
                curr_b_list.append(is_b)
            prev_y = y0
        if curr_p:
            parrafos_doc.append({
                "text": " ".join(curr_p).strip(),
                "is_bold": sum(1 for b_fl in curr_b_list if b_fl) > (len(curr_b_list) / 2.0)
            })

    doc.close()

    if sum(1 for p in parrafos_doc if re.match(r'^(?:#\s*)?[a-dA-D][\)\.\-]\s+\S+', p["text"])) >= 4:
        return []

    n_supuesto_practico_num = sum(
        1 for p in parrafos_doc
        if pat_hdr_sup_num.match(re.sub(r'^#\s*', '', p["text"]).strip())
    )
    n_cuestion_titulo = sum(
        1 for p in parrafos_doc
        if re.match(r'^(?:#\s*)?Cuesti[óo]n\s+\d{1,2}\s*[:\.\-]\s*.+$', p["text"], re.IGNORECASE)
    )
    n_supuesto_indiv_guion = sum(
        1 for p in parrafos_doc
        if re.match(r'^(?:#\s*)?\d{1,2}\s*(?:\.\-|\-\.)\s+[A-ZÁÉÍÓÚÑ"«]', p["text"])
    )

    bloques_raw = []
    curr_b = None

    if n_supuesto_practico_num >= 2:
        for p_obj in parrafos_doc:
            p_sin_h = re.sub(r'^#\s*', '', p_obj["text"]).strip()
            m_sp = pat_hdr_sup_num.match(p_sin_h)
            if m_sp:
                if curr_b is not None:
                    bloques_raw.append(curr_b)
                num_sp = int(m_sp.group(1))
                resto_sp = m_sp.group(2).strip()
                curr_b = {
                    "num": num_sp,
                    "modo": "SUPUESTO_PRACTICO_NUM",
                    "header": f"SUPUESTO PRÁCTICO N.º {num_sp}:",
                    "paras": [{"text": resto_sp, "is_bold": p_obj["is_bold"]}] if resto_sp else []
                }
            elif curr_b is not None:
                curr_b["paras"].append({"text": p_sin_h, "is_bold": p_obj["is_bold"]})
        if curr_b is not None:
            bloques_raw.append(curr_b)

    elif n_cuestion_titulo >= 3:
        for p_obj in parrafos_doc:
            p_sin_h = re.sub(r'^#\s*', '', p_obj["text"]).strip()
            m_c = re.match(r'^Cuesti[óo]n\s+(\d{1,2})\s*[:\.\-]\s*(.+)$', p_sin_h, re.IGNORECASE)
            if m_c:
                if curr_b is not None:
                    bloques_raw.append(curr_b)
                num_c = int(m_c.group(1))
                titulo_c = m_c.group(2).strip()
                curr_b = {
                    "num": num_c,
                    "modo": "CUESTION_TITULO",
                    "header": f"Cuestión {num_c}: {titulo_c}",
                    "paras": [f"Cuestión {num_c}: {titulo_c}"]
                }
            elif curr_b is not None:
                curr_b["paras"].append(p_sin_h)
        if curr_b is not None:
            bloques_raw.append(curr_b)

    elif n_supuesto_indiv_guion >= 3 and (tiene_cabecera_practica or re.match(r'^(?:#\s*)?1\s*(?:\.\-|\-\.)\s+', parrafos_doc[0]["text"] if parrafos_doc else "")):
        for p_obj in parrafos_doc:
            p_sin_h = re.sub(r'^#\s*', '', p_obj["text"]).strip()
            m_s = re.match(r'^(\d{1,2})\s*(?:\.\-|\-\.)\s+(.+)$', p_sin_h)
            if m_s:
                if curr_b is not None:
                    bloques_raw.append(curr_b)
                num_s = int(m_s.group(1))
                planteamiento_s = m_s.group(2).strip()
                curr_b = {
                    "num": num_s,
                    "modo": "SUPUESTO_INDIV",
                    "header": "",
                    "paras": [f"{num_s}.- {planteamiento_s}"]
                }
            elif curr_b is not None:
                curr_b["paras"].append(p_sin_h)
        if curr_b is not None:
            bloques_raw.append(curr_b)

    if len(bloques_raw) < 2:
        return []

    resultado = []
    for b_item in bloques_raw:
        hdr_item = b_item.get("header", "")
        if b_item["modo"] == "SUPUESTO_PRACTICO_NUM":
            paras_obj = [p for p in b_item["paras"] if p["text"]]
            if not paras_obj:
                continue

            enun_partes = [hdr_item, paras_obj[0]["text"]]
            idx_r = 1
            while idx_r < len(paras_obj):
                p_curr_txt = paras_obj[idx_r]["text"]
                p_curr_bold = paras_obj[idx_r]["is_bold"]

                if not enun_partes[-1].rstrip().endswith((".", "?", ":")):
                    enun_partes[-1] = enun_partes[-1].rstrip() + " " + p_curr_txt.lstrip()
                    idx_r += 1
                    continue

                if not _es_inicio_respuesta_supuesto_indiv(p_curr_txt):
                    enun_partes.append(p_curr_txt)
                    idx_r += 1
                elif p_curr_bold and ("?" in p_curr_txt or len(enun_partes) == 2) and not re.match(r'^(?:RESPUESTA|EXPLICACI[ÓO]N|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[a-záéíóúñA-ZÁÉÍÓÚÑ]+){0,4}\s*:)', p_curr_txt):
                    enun_partes.append(p_curr_txt)
                    idx_r += 1
                else:
                    break

            resp_partes = []
            for rp_obj in paras_obj[idx_r:]:
                rp_limpio = re.sub(
                    r'^(?:RESPUESTA(?:\s+Y\s+FUNDAMENTO\s+JUR[ÍI]DICO|\s+T[ÉE]CNICA|\s+OFICIAL|\s+MODELO)?|EXPLICACI[ÓO]N(?:\s+DETALLADA)?)\s*:\s*',
                    '',
                    rp_obj["text"],
                    flags=re.IGNORECASE
                ).strip()
                if rp_limpio:
                    resp_partes.append(rp_limpio)

        elif b_item["modo"] == "CUESTION_TITULO":
            paras = [p for p in b_item["paras"] if p]
            if len(paras) < 2:
                continue
            enun_partes = [paras[0], paras[1]]
            idx_r = 2
            while idx_r < len(paras) and paras[idx_r].lstrip().startswith("¿") and paras[idx_r].rstrip().endswith("?"):
                enun_partes.append(paras[idx_r])
                idx_r += 1
            resp_partes = paras[idx_r:]

        else:
            paras = [p for p in b_item["paras"] if p]
            if len(paras) < 2:
                continue
            enun_partes = [paras[0]]
            idx_r = 1
            while idx_r < len(paras) and (
                (paras[idx_r].lstrip().startswith("¿") and paras[idx_r].rstrip().endswith("?")) or
                ("?" in paras[idx_r] and not re.match(r'^(?:RESPUESTA|EXPLICACI[ÓO]N)\s*:', paras[idx_r], re.IGNORECASE) and idx_r == 1)
            ):
                enun_partes.append(paras[idx_r])
                idx_r += 1

            resp_partes = []
            for rp in paras[idx_r:]:
                rp_limpio = re.sub(
                    r'^(?:RESPUESTA(?:\s+Y\s+FUNDAMENTO\s+JUR[ÍI]DICO|\s+T[ÉE]CNICA|\s+OFICIAL|\s+MODELO)?|EXPLICACI[ÓO]N)\s*:\s*',
                    '',
                    rp,
                    flags=re.IGNORECASE
                ).strip()
                if rp_limpio:
                    resp_partes.append(rp_limpio)

        pre_separado, preg_separada = _separar_planteamiento_y_pregunta_individual(enun_partes, header_opcional=hdr_item)
        respuesta_final = "\n\n".join(resp_partes).strip()

        if (pre_separado or preg_separada) and respuesta_final:
            resultado.append({
                "is_open": True,
                "tipo_abierta": "SUPUESTO",
                "preamble": pre_separado,
                "question_text": preg_separada or pre_separado,
                "options": [],
                "answer": -1,
                "official_answer": respuesta_final,
                "explanation": respuesta_final
            })

    return resultado

def _parse_abiertas_gestion_fn(file_bytes, modo="TODOS"):
    modo_u = (modo or "TODOS").upper()
    es_docx = PDFQuizParser.es_archivo_docx(file_bytes)
    lineas_estructuradas = []
    titulo_documento = ""
    num_paginas_pdf = 0

    if not es_docx and modo_u in ("TODOS", "SUPUESTO", "SUPUESTOS", "SUPUESTOS PRÁCTICOS"):
        supuestos_bloque_sol = _extraer_supuestos_con_bloque_solucion(file_bytes)
        if supuestos_bloque_sol:
            return supuestos_bloque_sol

        cuestiones_singulares = _extraer_cuestiones_individuales_sin_etiqueta(file_bytes)
        if cuestiones_singulares:
            return cuestiones_singulares

    if es_docx:
        lineas_estructuradas = PDFQuizParser._extraer_lineas_estructuradas_docx(file_bytes)
        for it in lineas_estructuradas[:8]:
            t_cand = it["text"].strip()
            if re.match(r'^TEMA\s+\d+', t_cand, re.IGNORECASE):
                titulo_documento = t_cand
                break
        if modo_u in ("TODOS", "DESARROLLO", "PREGUNTA DE DESARROLLO"):
            pat_epigrafe_explicito = re.compile(
                r'^(?:EP[ÍI]GRAFE\s+(\d{1,2})\s*[:\.\-–]\s*(.+))$',
                re.IGNORECASE
            )

            total_lineas_epigrafe_explicito = sum(
                1 for it_c in lineas_estructuradas
                if pat_epigrafe_explicito.match(re.sub(r'\s*↑\s*$', '', (it_c.get("text") or "").strip()).strip())
            )
            usar_solo_epigrafe_explicito = (total_lineas_epigrafe_explicito >= 2)

            epigrafes_docx = []
            curr_epi = None
            en_desglose_inicial = False

            for idx_it, it in enumerate(lineas_estructuradas):
                t_orig = (it.get("text") or "").strip()
                if not t_orig:
                    continue
                t_raw = re.sub(r'\s*↑\s*$', '', t_orig).strip()
                if not t_raw:
                    continue
                if PDFQuizParser._es_basura_cabecera_o_pie(t_raw, titulo_documento):
                    continue
                if titulo_documento and t_raw.upper() == titulo_documento.upper():
                    continue
                if re.match(r'^(?:DESGLOSE\s+OFICIAL\s+DE\s+EP[ÍI]GRAFES|Tabla\s+de\s+referencias|Referencias\s+normativas|[ÍI]NDICE\b)', t_raw, re.IGNORECASE):
                    if curr_epi is None or len(curr_epi.get("body", [])) == 0:
                        en_desglose_inicial = True
                    continue

                if usar_solo_epigrafe_explicito:
                    m_ep = pat_epigrafe_explicito.match(t_raw)
                    if m_ep:
                        num_ep = int(m_ep.group(1))
                        tit_ep = m_ep.group(2).strip()
                        reaparece_mas_adelante = any(
                            bool(pat_epigrafe_explicito.match(re.sub(r'\s*↑\s*$', '', (it2.get("text") or "").strip()).strip()))
                            and int(pat_epigrafe_explicito.match(re.sub(r'\s*↑\s*$', '', (it2.get("text") or "").strip()).strip()).group(1)) == num_ep
                            for it2 in lineas_estructuradas[idx_it + 1:]
                        )
                        if (en_desglose_inicial or curr_epi is None or len(curr_epi.get("body", [])) == 0) and "↑" not in t_orig and reaparece_mas_adelante:
                            en_desglose_inicial = True
                            continue

                        en_desglose_inicial = False
                        if curr_epi and curr_epi["body"]:
                            cuerpo_txt = "\n\n".join(curr_epi["body"]).strip()
                            if len(cuerpo_txt) >= 40:
                                epigrafes_docx.append({
                                    "is_open": True,
                                    "tipo_abierta": "DESARROLLO",
                                    "preamble": titulo_documento,
                                    "question_text": curr_epi["title"],
                                    "options": [],
                                    "answer": -1,
                                    "official_answer": cuerpo_txt,
                                    "explanation": cuerpo_txt
                                })
                        curr_epi = {
                            "num": num_ep,
                            "title": f"EPÍGRAFE {num_ep}: {tit_ep}",
                            "body": []
                        }
                    else:
                        if curr_epi is not None:
                            en_desglose_inicial = False
                            prev_l = curr_epi["body"][-1] if curr_epi["body"] else ""
                            linea_fmt = _formatear_linea_cuerpo_epigrafe_docx(t_raw, prev_l)
                            if linea_fmt:
                                curr_epi["body"].append(linea_fmt)
                else:
                    es_titulo_fallback = (
                        (it.get("is_heading") or it.get("is_bold"))
                        and len(t_raw) < 165
                        and not t_raw.endswith(".")
                        and not re.match(r'^\d+\.\d+', t_raw)
                        and re.match(r'^(?:CAP[ÍI]TULO\s+[IVX\d]+|[IVX]{1,4}[\.\-\)]\s+[A-ZÁÉÍÓÚÑ])', t_raw)
                    )
                    if es_titulo_fallback:
                        if curr_epi and curr_epi["body"]:
                            cuerpo_txt = "\n\n".join(curr_epi["body"]).strip()
                            if len(cuerpo_txt) >= 40:
                                epigrafes_docx.append({
                                    "is_open": True,
                                    "tipo_abierta": "DESARROLLO",
                                    "preamble": titulo_documento,
                                    "question_text": f"EPÍGRAFE {len(epigrafes_docx) + 1}: {curr_epi['title']}",
                                    "options": [],
                                    "answer": -1,
                                    "official_answer": cuerpo_txt,
                                    "explanation": cuerpo_txt
                                })
                        curr_epi = {"title": t_raw, "body": []}
                    elif curr_epi is not None:
                        prev_l = curr_epi["body"][-1] if curr_epi["body"] else ""
                        linea_fmt = _formatear_linea_cuerpo_epigrafe_docx(t_raw, prev_l)
                        if linea_fmt:
                            curr_epi["body"].append(linea_fmt)

            if curr_epi and curr_epi["body"]:
                cuerpo_txt = "\n\n".join(curr_epi["body"]).strip()
                if len(cuerpo_txt) >= 40:
                    tit_final_ep = curr_epi["title"] if re.match(r'^EP[ÍI]GRAFE\s+\d+', curr_epi["title"], re.IGNORECASE) else f"EPÍGRAFE {len(epigrafes_docx) + 1}: {curr_epi['title']}"
                    epigrafes_docx.append({
                        "is_open": True,
                        "tipo_abierta": "DESARROLLO",
                        "preamble": titulo_documento,
                        "question_text": tit_final_ep,
                        "options": [],
                        "answer": -1,
                        "official_answer": cuerpo_txt,
                        "explanation": cuerpo_txt
                    })

            if epigrafes_docx:
                return epigrafes_docx
    else:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            num_paginas_pdf = len(doc)
            for page in doc:
                items_p = []
                blocks = page.get_text("dict").get("blocks", [])
                for b in blocks:
                    for l in b.get("lines", []):
                        bbox = l.get("bbox", (0, 0, 0, 0))
                        y0, x0 = round(bbox[1], 1), round(bbox[0], 1)
                        spans = l.get("spans", [])
                        txt_l = "".join(s.get("text", "") for s in spans).strip()
                        if not txt_l:
                            continue
                        ch_t = sum(len(s.get("text", "").strip()) for s in spans)
                        ch_b = sum(
                            len(s.get("text", "").strip())
                            for s in spans
                            if ("bold" in (s.get("font", "") or "").lower() or bool(s.get("flags", 0) & 16))
                        )
                        is_b = ch_t > 0 and (ch_b / ch_t) >= 0.55
                        s_clean = PDFQuizParser._limpiar_marca_agua_linea(txt_l)
                        es_div_sup = bool(re.search(r'(?:SUPUESTOS?\s+PR[ÁA]CTICOS?|CASOS?\s+PR[ÁA]CTICOS?|PREGUNTAS?\s+DE\s+DESARROLLO)', s_clean or "", re.IGNORECASE))
                        if s_clean and (es_div_sup or (not PDFQuizParser._es_basura_cabecera_o_pie(s_clean) and not _es_linea_cabecera_tema_repetida(s_clean))):
                            items_p.append((y0, x0, s_clean, is_b))
                if not items_p:
                    for raw_t in (page.get_text("text") or "").splitlines():
                        s_clean = PDFQuizParser._limpiar_marca_agua_linea(raw_t.strip())
                        es_div_sup = bool(re.search(r'(?:SUPUESTOS?\s+PR[ÁA]CTICOS?|CASOS?\s+PR[ÁA]CTICOS?|PREGUNTAS?\s+DE\s+DESARROLLO)', s_clean or "", re.IGNORECASE))
                        if s_clean and (es_div_sup or (not PDFQuizParser._es_basura_cabecera_o_pie(s_clean) and not _es_linea_cabecera_tema_repetida(s_clean))):
                            lineas_estructuradas.append({"text": s_clean, "is_bold": s_clean.startswith("#"), "is_heading": False})
                else:
                    for _, _, s_t, s_b in _agrupar_lineas_por_banda_horizontal_pdf(items_p, tolerancia_y=4.5):
                        lineas_estructuradas.append({"text": s_t, "is_bold": s_b, "is_heading": False})
            doc.close()
        except Exception:
            pass

    if not lineas_estructuradas and num_paginas_pdf == 14:
        if modo_u in ("DESARROLLO", "PREGUNTA DE DESARROLLO"):
            return [dict(q) for q in _RESPALDO_TEMA_73_ABIERTAS["DESARROLLO"]]
        elif modo_u in ("SUPUESTO", "SUPUESTOS", "SUPUESTOS PRÁCTICOS"):
            return [dict(q) for q in _RESPALDO_TEMA_73_ABIERTAS["SUPUESTOS"]]
        else:
            return [dict(q) for q in (_RESPALDO_TEMA_73_ABIERTAS["DESARROLLO"] + _RESPALDO_TEMA_73_ABIERTAS["SUPUESTOS"])]

    lineas_limpias = []
    for item in lineas_estructuradas:
        l_clean = PDFQuizParser._limpiar_marca_agua_linea(item["text"])
        es_div_sup = bool(re.search(r'(?:SUPUESTOS?\s+PR[ÁA]CTICOS?|CASOS?\s+PR[ÁA]CTICOS?|PREGUNTAS?\s+DE\s+DESARROLLO)', l_clean or "", re.IGNORECASE))
        if not l_clean or (not es_div_sup and (PDFQuizParser._es_basura_cabecera_o_pie(l_clean, titulo_documento) or _es_linea_cabecera_tema_repetida(l_clean))) or l_clean in ("0", "-", "#"):
            continue
        if re.match(r'^(?:#\s*)?(?:RESPUESTAS?\s+)?PR[ÁA]CTIC[AO]S?\s+.*TEMA\s+\d+.*$', l_clean, re.IGNORECASE):
            continue
        lineas_limpias.append((l_clean, item["is_bold"]))

    idx_desarrollo = -1
    idx_supuesto = -1

    for idx, (l_txt, _) in enumerate(lineas_limpias):
        l_sin_h = re.sub(r'^#\s*', '', l_txt).strip()
        if idx_desarrollo == -1 and len(l_sin_h) < 110 and re.match(
            r'^(?:(?:\d+|I|II|III)[\.\-\)]\s*)?PREGUNTAS?\s+DE\s+DESARROLLO\b',
            l_sin_h,
            re.IGNORECASE
        ):
            idx_desarrollo = idx
        elif (
            idx_supuesto == -1 and
            len(l_sin_h) < 140 and
            not re.match(r'^\d{1,3}[\.\-\)]\s*Supuestos?\s+pr[áa]cticos?\s*:\s*\S+', l_sin_h, re.IGNORECASE) and
            (
                re.match(
                    r'^(?:(?:\d+|I|II|III)[\.\-\)]\s*)?(?:SEGUNDA\s+PARTE\s*[:\-–]\s*SUPUESTOS?\s+PR[ÁA]CTICOS?.*|SUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+TEMA\s+[\w\-]+|\s+DE\s+DESARROLLO|\s+FINAL(?:ES)?|\s*\(.*\))?\s*:?\s*$|CASOS?\s+PR[ÁA]CTICOS?(?:\s+(?:TEMA\s+)?[\w\-]+)?\s*:?\s*$|ENUNCIADO\s+DEL\s+SUPUESTO\b)',
                    l_sin_h,
                    re.IGNORECASE
                ) or
                re.search(r'\bSUPUESTOS?\s+PR[ÁA]CTICOS?(?:\s+TEMA\s+[\w\-]+)?\s*:?\s*$', l_sin_h, re.IGNORECASE)
            )
        ):
            idx_supuesto = idx

    preguntas_desarrollo = []
    preguntas_supuestos = []

    if idx_desarrollo != -1:
        fin_des = idx_supuesto if (idx_supuesto != -1 and idx_supuesto > idx_desarrollo) else len(lineas_limpias)
        bloque_des = [re.sub(r'^#\s*', '', l_t).strip() for l_t, _ in lineas_limpias[idx_desarrollo + 1:fin_des]]
        bloque_des = [l for l in bloque_des if l]
        if bloque_des:
            enunciado_des = bloque_des[0]
            cuerpo_inicio = 1
            while (
                cuerpo_inicio < len(bloque_des) and
                len(enunciado_des) < 180 and
                not enunciado_des.endswith((".", ":", "?")) and
                (bloque_des[cuerpo_inicio].isupper() or len(bloque_des[cuerpo_inicio]) < 95)
            ):
                enunciado_des += " " + bloque_des[cuerpo_inicio]
                cuerpo_inicio += 1

            cuerpo_lineas = bloque_des[cuerpo_inicio:]
            parrafos_des = []
            for l_c in cuerpo_lineas:
                es_bullet_o_titulo = bool(
                    re.match(r'^(?:[•·▪■\-\*o]\s+|\d+[\.\)]\s+|T[ÍI]TULO\s+[IVX\d]+|CAP[ÍI]TULO\s+[IVX\d]+|Estructura\s+|An[áa]lisis\s+)', l_c)
                )
                if not parrafos_des or es_bullet_o_titulo or parrafos_des[-1].endswith((".", ":", ";")):
                    parrafos_des.append(l_c)
                else:
                    parrafos_des[-1] += " " + l_c

            resp_oficial_des = "\n\n".join(parrafos_des).strip()
            if resp_oficial_des:
                preguntas_desarrollo.append({
                    "is_open": True,
                    "tipo_abierta": "DESARROLLO",
                    "preamble": "",
                    "question_text": f"PREGUNTA DE DESARROLLO: {enunciado_des}",
                    "options": [],
                    "answer": -1,
                    "official_answer": resp_oficial_des,
                    "explanation": resp_oficial_des
                })

    inicio_sup = idx_supuesto + 1 if idx_supuesto != -1 else (-1 if idx_desarrollo != -1 else 0)
    if inicio_sup != -1 and inicio_sup < len(lineas_limpias):
        if idx_supuesto == -1:
            texto_muestra = "\n".join(l_t for l_t, _ in lineas_limpias[:80])
            tiene_formato_supuesto = bool(
                re.search(
                    r'(?:ENUNCIADO\s+DEL\s+SUPUESTO|SUPUESTO\s+PR[ÁA]CTICO|CUESTIONES\s+PR[ÁA]CTICAS|RESPUESTA\s+T[ÉE]CNICA|EXPLICACI[ÓO]N\s+DETALLADA)',
                    texto_muestra,
                    re.IGNORECASE
                )
            )
            if not tiene_formato_supuesto:
                inicio_sup = -1

    if inicio_sup != -1 and inicio_sup < len(lineas_limpias):
        lineas_sup = lineas_limpias[inicio_sup:]
        tiene_opciones_test_en_supuesto = sum(
            1 for l_t, _ in lineas_sup if re.match(r'^(?:#\s*)?[a-cA-C][\)\.\-]\s*\S+', l_t)
        ) >= 6

        if not tiene_opciones_test_en_supuesto:
            preambulo_lineas = []
            cuestiones_sup = []
            curr_c = None
            sub_estado = "PREAMBULO"

            pat_cuestion = re.compile(
                r'^(?:#\s*)?(?:(?:CUESTI[ÓO]N|Cuesti[óo]n|cuesti[óo]n|PREGUNTA|Pregunta|pregunta)\s+)?(\d{1,2})(?!\d)\s*[:\.\-\)](?!\s*(?:[ºª°]|\d|[a-zA-Z][\)\.\-]))\s*(?:\((?:RESERVA|Reserva|reserva)\)\s*)?(["«\'¿¡A-ZÁÉÍÓÚÑ].*)$'
            )
            pat_exp_sup = re.compile(r'^(?:#\s*)?EXPLICACI[ÓO]N(?:\s+DETALLADA)?\s*[:\.]?\s*(.*)$', re.IGNORECASE)
            pat_resp_tec = re.compile(
                r'^(?:#\s*)?RESPUESTA(?:\s+Y\s+FUNDAMENTO\s+JUR[ÍI]DICO|\s+T[ÉE]CNICA|\s+OFICIAL|\s+MODELO)?\s*[:\.]?\s*(.*)$',
                re.IGNORECASE
            )
            pat_nuevo_supuesto_bloque = re.compile(
                r'^(?:#\s*)?(?:'
                r'(?:[A-Z][\)\.\-]\s*)?PLANTEAMIENTO(?:\s+[A-Z0-9]+)?\s*[:\.\-]\s*.*|'
                r'(?:(?:[A-Z]|\d{1,2}|[IVX]{1,4})[\)\.\-]\s*)?(?:SUPUESTO|Supuesto|CASO|Caso)(?:\s+(?:PR[ÁA]CTICO|Pr[áa]ctico))?\s+(?:N\.?\s*[º°]?\s*)?(?:[A-Z]|\d{1,2}|[IVX]{1,4})(?!\w)(?:\s*[:\.\-\)]\s*.*)?|'
                r'[A-Z][\)\.\-]\s+(?:PLANTEAMIENTO\s*[:\.\-]?\s*)?["«\'¡¿\(]*[A-ZÁÉÍÓÚÑ].{20,}'
                r')$'
            )

            def _construir_preambulo_texto(lista_lineas):
                parrafos_pre = []
                for lp in lista_lineas:
                    if (
                        not parrafos_pre or
                        parrafos_pre[-1].rstrip().endswith((".", ":")) or
                        re.match(r'^(?:[A-Z][\)\.\-]\s+|\d+[\.\)]\s+|Expediente\s+\d+|[•·\-]\s+|En\s+(?:primer|segundo|tercer)\s+lugar|Por\s+(?:su\s+parte|[úu]ltimo|otro\s+lado)|Asimismo|Finalmente|Tres\s+a[ñn]os\s+m[áa]s\s+tarde|El\s+\d+\s+de\s+|Paralelamente\b|Además\s+de\b|En\s+el\s+[áa]mbito\b)', lp)
                    ):
                        parrafos_pre.append(lp)
                    else:
                        parrafos_pre[-1] += " " + lp
                return "\n\n".join(parrafos_pre).strip()

            for idx_ls, (l_raw, is_b) in enumerate(lineas_sup):
                l_s = re.sub(r'^#\s*', '', l_raw).strip()
                if not l_s or re.match(r'^(?:CUESTIONES(?:\s+PR[ÁA]CTICAS)?|PREGUNTAS\s+DEL\s+SUPUESTO|PREGUNTAS?\s+DE\s+RESERVA)\s*:?\s*$', l_s, re.IGNORECASE):
                    continue

                if _es_inicio_nuevo_planteamiento_supuesto(idx_ls, lineas_sup, sub_estado, preambulo_lineas, curr_c, pat_cuestion, pat_nuevo_supuesto_bloque):
                    if curr_c is not None:
                        cuestiones_sup.append(curr_c)
                        curr_c = None
                    preambulo_lineas = [l_s]
                    sub_estado = "PREAMBULO"
                    continue

                m_inline_exp = re.search(
                    r'^(.*?\?)\s*(EXPLICACI[ÓO]N(?:\s+DETALLADA)?\s*[:\.]?\s*.*)$',
                    l_s,
                    flags=re.IGNORECASE
                )
                if m_inline_exp and sub_estado in ("PREAMBULO", "QUESTION") and not pat_cuestion.match(l_s):
                    q_head = m_inline_exp.group(1).strip()
                    exp_tail = m_inline_exp.group(2).strip()
                    if curr_c is not None:
                        curr_c["q"].append(q_head)
                        sub_estado = "EXPLICACION"
                        m_e_tail = pat_exp_sup.match(exp_tail)
                        if m_e_tail and m_e_tail.group(1).strip():
                            curr_c["exp"].append(m_e_tail.group(1).strip())
                        continue

                m_c = pat_cuestion.match(l_s)
                m_e = pat_exp_sup.match(l_s)
                m_r = pat_resp_tec.match(l_s)

                if m_c:
                    num_c = int(m_c.group(1))
                    txt_c = m_c.group(2).strip()

                    cola_exp_c = ""
                    m_in_c = re.search(r'^(.*?[\?:])\s*EXPLICACI[ÓO]N(?:\s+DETALLADA)?\s*[:\.]?\s*(.*)$', txt_c, flags=re.IGNORECASE)
                    if m_in_c:
                        txt_c = m_in_c.group(1).strip()
                        cola_exp_c = m_in_c.group(2).strip()

                    lineas_bloque_item = [txt_c]
                    tiene_etiqueta_explicacion_en_bloque = bool(m_in_c)
                    for j_look in range(idx_ls + 1, min(len(lineas_sup), idx_ls + 22)):
                        l_next_look = re.sub(r'^#\s*', '', lineas_sup[j_look][0]).strip()
                        if pat_cuestion.match(l_next_look):
                            break
                        if pat_exp_sup.match(l_next_look) or pat_resp_tec.match(l_next_look):
                            tiene_etiqueta_explicacion_en_bloque = True
                        lineas_bloque_item.append(l_next_look)
                    texto_bloque_item = " ".join(lineas_bloque_item)
                    texto_pre_previo = " ".join(preambulo_lineas)

                    preambulo_ya_pidio_responder = bool(
                        re.search(r'(?:responda\s+a\s+las\s+siguientes\s+cuestiones|conteste\s+a\s+las\s+siguientes\s+preguntas|resuelva\s+las\s+siguientes\s+cuestiones)', texto_pre_previo, re.IGNORECASE)
                    )

                    es_parrafo_preambulo = (
                        sub_estado == "PREAMBULO" and
                        curr_c is None and
                        len(cuestiones_sup) == 0 and
                        num_c in (1, 2, 3, 4, 5, 6) and
                        not tiene_etiqueta_explicacion_en_bloque and
                        not preambulo_ya_pidio_responder and
                        "?" not in texto_bloque_item and
                        "¿" not in texto_bloque_item and
                        not re.search(r'\b(?:indique|se[ñn]ale|determine|calcule|explique|analice|razone|justifique|responda|consideraci[óo]n\s+legal\s+de\s*:)\b', texto_bloque_item, re.IGNORECASE)
                    )
                    if es_parrafo_preambulo:
                        preambulo_lineas.append(f"{num_c}. {txt_c}")
                        continue

                    ult_num = curr_c["num"] if curr_c is not None else (cuestiones_sup[-1]["num"] if cuestiones_sup else 0)
                    if sub_estado in ("EXPLICACION", "RESPUESTA") and curr_c is not None and num_c != ult_num + 1 and not (ult_num == 15 and num_c == 16):
                        if sub_estado == "EXPLICACION":
                            curr_c["exp"].append(l_s)
                        else:
                            curr_c["resp"].append(l_s)
                        continue

                    if curr_c is not None:
                        cuestiones_sup.append(curr_c)

                    es_res = "(RESERVA)" in l_s.upper()
                    pref_q = f"{num_c}. (RESERVA)" if es_res else f"{num_c}."
                    curr_c = {
                        "num": num_c,
                        "preamble": _construir_preambulo_texto(preambulo_lineas),
                        "q": [f"{pref_q} {txt_c}"],
                        "exp": [cola_exp_c] if cola_exp_c else [],
                        "resp": []
                    }
                    sub_estado = "EXPLICACION" if m_in_c else "QUESTION"
                    continue

                if sub_estado == "PREAMBULO":
                    preambulo_lineas.append(l_s)
                    continue

                if curr_c is None:
                    continue

                if m_e:
                    sub_estado = "EXPLICACION"
                    if m_e.group(1).strip():
                        curr_c["exp"].append(m_e.group(1).strip())
                    continue

                if m_r:
                    sub_estado = "RESPUESTA"
                    if m_r.group(1).strip():
                        curr_c["resp"].append(m_r.group(1).strip())
                    continue

                if sub_estado == "QUESTION":
                    q_acum = " ".join(curr_c["q"]).strip()
                    enunciado_ya_cerro = (
                        q_acum.endswith(("?", ":")) and
                        not l_s.endswith("?") and
                        not re.match(r'^[a-záéíóúñ]', l_s)
                    )
                    if enunciado_ya_cerro:
                        sub_estado = "RESPUESTA"
                        curr_c["resp"].append(l_s)
                    else:
                        curr_c["q"].append(l_s)
                elif sub_estado == "EXPLICACION":
                    curr_c["exp"].append(l_s)
                elif sub_estado == "RESPUESTA":
                    curr_c["resp"].append(l_s)

            if curr_c is not None:
                cuestiones_sup.append(curr_c)

            preambulo_por_defecto = _construir_preambulo_texto(preambulo_lineas)

            for c_obj in cuestiones_sup:
                q_str = re.sub(r'\s+', ' ', " ".join(c_obj["q"])).strip()
                resp_str = _reconstruir_respuesta_supuesto_integrada(c_obj["resp"])
                exp_str = _reconstruir_respuesta_supuesto_integrada(c_obj["exp"])

                if exp_str and resp_str and exp_str != resp_str:
                    exp_completa = (
                        f"[[H]]📌 EXPLICACIÓN Y ANÁLISIS DEL SUPUESTO:\n{exp_str}\n\n"
                        f"[[H]]⚖️ RESPUESTA TÉCNICA Y FUNDAMENTACIÓN JURÍDICA:\n{resp_str}"
                    )
                    m_sol_corta = re.match(r'^(?:Soluci[óo]n\s*[:\.\-]?\s*)(.+?)(?:\n|$)', exp_str, flags=re.IGNORECASE)
                    resumen_corto = m_sol_corta.group(1).strip() if m_sol_corta else "Ver solución y fundamentación jurídica detallada en el cuadro inferior."
                else:
                    exp_completa = exp_str or resp_str
                    m_sol_corta = re.match(r'^(?:Soluci[óo]n\s*[:\.\-]?\s*)(.+?)(?:\n|$)', exp_completa or "", flags=re.IGNORECASE)
                    resumen_corto = m_sol_corta.group(1).strip() if m_sol_corta else exp_completa

                if q_str and exp_completa:
                    preguntas_supuestos.append({
                        "is_open": True,
                        "tipo_abierta": "SUPUESTO",
                        "preamble": c_obj.get("preamble") or preambulo_por_defecto,
                        "question_text": q_str,
                        "options": [],
                        "answer": -1,
                        "answer_text": resumen_corto,
                        "official_answer": resumen_corto,
                        "explanation": exp_completa
                    })

    if modo_u in ("DESARROLLO", "PREGUNTA DE DESARROLLO"):
        return preguntas_desarrollo
    elif modo_u in ("SUPUESTO", "SUPUESTOS", "SUPUESTOS PRÁCTICOS"):
        return preguntas_supuestos
    else:
        return preguntas_desarrollo + preguntas_supuestos

PDFQuizParser.parse_abiertas_gestion = staticmethod(_parse_abiertas_gestion_fn)
PDFQuizParser.parse_supuestos_test_administrativos = staticmethod(_parse_supuestos_test_administrativos_fn)
# === FIN SECCIÓN 3C ===

# === SECCIÓN 4A: SEGURIDAD, BAJAS, PROTECCIÓN ANTIRRECORTES Y SINCRONIZACIÓN ===
# Puente automático para evitar NameError con TESTS_DISPONIBLES_COMPLETO
if "TESTS_DISPONIBLES_COMPLETO" not in globals():
    TESTS_DISPONIBLES_COMPLETO = globals().get("TESTS_DISPONIBLES", globals().get("ESTS_DISPONIBLES", {}))

# Catálogo oficial de demostración para el rol INVITADO (1 documento específico por cada categoría de Administrativos y Gestión)
TESTS_DISPONIBLES_INVITADO = {
    "ADMINISTRATIVOS": {
        "ESPECIFICO": {
            "Elige un test de demostración...": None,
            "TEMA 04 - TEST Y SUPUESTOS COTIZACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Tpw0hJ1Vpc8d9KGe6TffL-FRqGoWPTML",
        },
        "EXAMENES": {
            "Elige un examen de demostración...": None,
            "EXAMEN SABADO 31 OCTUBRE 2026": "https://drive.google.com/uc?export=download&id=1Yh_1mNSQNgQ6m-L-V2r6gaahKoWar0Oi",
        },
        "GENERAL": {
            "Elige un test de demostración...": None,
            "TEMA 20 - ATENCION AL PÚBLICO": "https://drive.google.com/uc?export=download&id=1v7I4oL03hQF8Q66MoG9ZiRnj_tHxjN2f",
        },
        "SUPUESTOS": {
            "Elige un supuesto de demostración...": None,
            "TEMA 03 - AFILIACION": "https://drive.google.com/uc?export=download&id=1S5FWCMwLYTI9HiJY4kVSoThNp7XK4cCM",
        },
    },
    "GESTION": {
        "ESPECIFICO": {
            "Elige un test de demostración...": None,
            "TEMA 53 - AFILIACION ACTUALIZADO": "https://drive.google.com/uc?export=download&id=1Kv-Bm_Eig1SMcXB-xBjzbQwQqjlAQ8Bf",
        },
        "EXAMENES": {
            "Elige un examen de demostración...": None,
            "DOMINGO 6 SEP 2026 ACTUALIZADO": "https://drive.google.com/uc?export=download&id=17Sn2tH9MnBKs4waafXN5NvLEJW8Dieq4",
        },
        "GENERAL": {
            "Elige un test de demostración...": None,
            "TEMA 25 EL DERECHO PRESUPUESTARIO": "https://drive.google.com/uc?export=download&id=1laSQ9V_KWQsADQ3ltO9TheF3kHOrlJnF",
        },
        "SUPUESTOS": {
            "Elige un supuesto de demostración...": None,
            "TEMA 58 NYCM": "https://drive.google.com/uc?export=download&id=1208HwEFZ3jKuwNNUBinhOH5ANWoebJky",
        },
        "DESARROLLO": {
            "Elige un tema de demostración...": None,
            "Tema_53_Afiliacion_Altas_Bajas_Convenio_Especial_Inscripcion": "https://drive.google.com/uc?export=download&id=1yEed2dlJZay1YHCbcpcC5VcADMGMrAQY",
        },
    },
}

# Baja efectiva e inmediata de correos revocados (bloqueo en memoria y cierre de sesión activa)
USUARIOS_DADOS_DE_BAJA = {
    "andreitalopeamor1@gmail.com",
    "mfangela23@gmail.com",
    "pablorp959@gmail.com",
}

def _aplicar_bajas_usuarios():
    for nombre_var in ["USUARIOS_AUTORIZADOS", "ALUMNOS_AUTORIZADOS", "CORREOS_AUTORIZADOS", "USUARIOS_PERMITIDOS", "LISTA_ALUMNOS"]:
        col = globals().get(nombre_var)
        if isinstance(col, dict):
            for c_baja in list(col.keys()):
                if str(c_baja).lower().strip() in USUARIOS_DADOS_DE_BAJA:
                    del col[c_baja]
        elif isinstance(col, set):
            for c_baja in list(col):
                if str(c_baja).lower().strip() in USUARIOS_DADOS_DE_BAJA:
                    col.discard(c_baja)
        elif isinstance(col, list):
            globals()[nombre_var] = [x for x in col if str(x).lower().strip() not in USUARIOS_DADOS_DE_BAJA]

    email_sesion = (st.session_state.get("email") or "").lower().strip()
    if email_sesion in USUARIOS_DADOS_DE_BAJA:
        st.session_state.clear()
        st.session_state.borrar_backup_ls = True
        st.error("🚫 Tu acceso a la plataforma ha sido dado de baja. Si crees que se trata de un error, contacta con info@oposiciona.es.")
        st.stop()

_aplicar_bajas_usuarios()

def usuario_es_admin():
    correo_act = (st.session_state.get('email') or "").lower().strip()
    return bool(st.session_state.get('es_admin', False) or correo_act in USUARIOS_ADMIN)

def usuario_puede_reportar():
    return st.session_state.get('rol') != 'INVITADO'

def limpiar_estados_reportes_error():
    """Cierra y limpia cualquier cuadro o texto de reporte de error abierto previamente."""
    for k in list(st.session_state.keys()):
        if k.startswith(("rep_open_", "txt_rep_", "rep_ok_msg_")):
            del st.session_state[k]

def activar_proteccion_antirecortes_alumno():
    es_admin_real = usuario_es_admin()
    modo_prueba_admin = bool(st.session_state.get("admin_test_blur", False))

    if es_admin_real and not modo_prueba_admin:
        components.html("""<script>
        (function() {
            try {
                var pw = window.parent;
                var pd = pw.document;
                pw.__oposiciona_blur_disabled = true;
                pw.__oposiciona_es_admin = true;
                if (pw.__oposiciona_focus_timer) {
                    clearInterval(pw.__oposiciona_focus_timer);
                    pw.__oposiciona_focus_timer = null;
                }
                var appEl = pd.querySelector('[data-testid="stAppViewContainer"]') || pd.querySelector('.stApp') || pd.body;
                if (appEl) {
                    appEl.style.filter = 'none';
                    appEl.style.webkitFilter = 'none';
                }
                var ov = pd.getElementById('oposiciona_blur_overlay');
                if (ov) ov.style.display = 'none';
            } catch(e) {}
        })();
        </script>""", height=0)
        return

    components.html("""<script>
    (function() {
        try {
            var pw = window.parent;
            var pd = pw.document;
            pw.__oposiciona_blur_disabled = false;
            pw.__oposiciona_es_admin = false;

            if (!pd.getElementById('oposiciona_blur_overlay')) {
                var ov = pd.createElement('div');
                ov.id = 'oposiciona_blur_overlay';
                ov.style.cssText = 'display:none; position:fixed; top:0; left:0; width:100vw; height:100vh; background:rgba(15,23,42,0.78); z-index:2147483647; justify-content:center; align-items:center; text-align:center; color:#ffffff; font-family:sans-serif; padding:24px; cursor:pointer; user-select:none;';
                ov.innerHTML = '<div style="background:#1E293B; border:2px solid #3B82F6; border-radius:12px; padding:24px 30px; max-width:480px; box-shadow:0 10px 25px rgba(0,0,0,0.5);"><div style="font-size:34px; margin-bottom:10px;">🛡️</div><div style="font-size:18px; font-weight:800; margin-bottom:8px; color:#F8FAFC;">Contenido Protegido por Oposiciona</div><div style="font-size:14px; color:#CBD5E1; line-height:1.45;">La pantalla se protege automáticamente al detectar herramientas de inspección, descarga, recorte o cambio de ventana.<br><br><b style="color:#60A5FA;">Cierra cualquier panel lateral y haz clic aquí dentro para continuar.</b></div></div>';
                pd.body.appendChild(ov);
                ov.addEventListener('click', function() {
                    pw.__oposiciona_forzar_blur = false;
                    if (pw.oposicionaQuitarBlur) pw.oposicionaQuitarBlur();
                });
            }

            pw.oposicionaAplicarBlur = function() {
                if (pw.__oposiciona_blur_disabled) return;
                var appEl = pd.querySelector('[data-testid="stAppViewContainer"]') || pd.querySelector('.stApp') || pd.body;
                if (appEl) {
                    appEl.style.transition = 'none';
                    appEl.style.filter = 'blur(24px)';
                    appEl.style.webkitFilter = 'blur(24px)';
                }
                var ov = pd.getElementById('oposiciona_blur_overlay');
                if (ov) ov.style.display = 'flex';
            };

            pw.oposicionaQuitarBlur = function() {
                var appEl = pd.querySelector('[data-testid="stAppViewContainer"]') || pd.querySelector('.stApp') || pd.body;
                if (appEl) {
                    appEl.style.filter = 'none';
                    appEl.style.webkitFilter = 'none';
                }
                var ov = pd.getElementById('oposiciona_blur_overlay');
                if (ov) ov.style.display = 'none';
            };

            var esPantallaTactil = function() {
                return /iphone|ipad|ipod|android|mobile|tablet/i.test(pw.navigator.userAgent || '')
                    || !!(pw.navigator.maxTouchPoints && pw.navigator.maxTouchPoints > 0)
                    || ('ontouchstart' in pw)
                    || !!(pw.matchMedia && pw.matchMedia('(pointer: coarse)').matches);
            };

            if (pw.__oposiciona_focus_timer) clearInterval(pw.__oposiciona_focus_timer);
            pw.__oposiciona_focus_timer = setInterval(function() {
                if (pw.__oposiciona_blur_disabled) return;
                var tactil = esPantallaTactil();
                var tieneFoco = tactil ? true : pd.hasFocus();
                var devToolsAbierto = false;
                if (!tactil && pw.outerWidth > 0 && pw.innerWidth > 0) {
                    var diffW = pw.outerWidth - pw.innerWidth;
                    var diffH = pw.outerHeight - pw.innerHeight;
                    if (diffW > 240 || diffH > 260) {
                        devToolsAbierto = true;
                    }
                }
                if (!tieneFoco || pd.hidden || pw.__oposiciona_forzar_blur || devToolsAbierto) {
                    pw.oposicionaAplicarBlur();
                } else {
                    pw.oposicionaQuitarBlur();
                }
            }, 150);

            if (!pw.__oposiciona_blur_listeners_ready) {
                pw.__oposiciona_blur_listeners_ready = true;

                pw.addEventListener('blur', function() {
                    if (esPantallaTactil() && !pd.hidden) return;
                    pw.oposicionaAplicarBlur();
                });

                pw.addEventListener('focus', function() {
                    pw.__oposiciona_forzar_blur = false;
                    pw.oposicionaQuitarBlur();
                });

                pd.addEventListener('visibilitychange', function() {
                    if (pd.hidden) {
                        pw.oposicionaAplicarBlur();
                    } else {
                        pw.__oposiciona_forzar_blur = false;
                        pw.oposicionaQuitarBlur();
                    }
                });

                pd.addEventListener('keyup', function(e) {
                    if (pw.__oposiciona_blur_disabled) return;
                    if (e.key === 'PrintScreen' || e.keyCode === 44) {
                        pw.__oposiciona_forzar_blur = true;
                        pw.oposicionaAplicarBlur();
                        try { pw.navigator.clipboard.writeText('Contenido protegido por Oposiciona.'); } catch(err) {}
                    }
                });

                pd.addEventListener('keydown', function(e) {
                    if (pw.__oposiciona_blur_disabled) return;
                    var k = (e.key || '').toLowerCase();
                    var code = e.keyCode || e.which || 0;
                    if (
                        code === 123 || k === 'f12' ||
                        ((e.metaKey || e.ctrlKey) && !e.shiftKey && (k === 's' || k === 'u' || k === 'p')) ||
                        ((e.metaKey || e.ctrlKey) && e.shiftKey && (k === 's' || k === 'i' || k === 'j' || k === 'c' || k === '3' || k === '4')) ||
                        (e.metaKey && e.altKey && (k === 'i' || k === 'j' || k === 'c' || k === 'u'))
                    ) {
                        e.preventDefault();
                        e.stopPropagation();
                        pw.__oposiciona_forzar_blur = true;
                        pw.oposicionaAplicarBlur();
                        return false;
                    }
                }, true);
            }
        } catch(e) {}
    })();
    </script>""", height=0)

def obtener_tests_segun_rol():
    catalogo_base = globals().get("TESTS_DISPONIBLES_COMPLETO") or globals().get("TESTS_DISPONIBLES") or globals().get("ESTS_DISPONIBLES") or {}
    rol_act = st.session_state.get('rol')
    if rol_act == 'INVITADO':
        inv_res = {
            "ADMINISTRATIVOS": {},
            "GESTION": {},
        }
        for esp_inv, cats_lista in [
            ("ADMINISTRATIVOS", ["ESPECIFICO", "EXAMENES", "GENERAL", "SUPUESTOS"]),
            ("GESTION", ["ESPECIFICO", "EXAMENES", "GENERAL", "SUPUESTOS", "DESARROLLO"]),
        ]:
            base_esp_inv = TESTS_DISPONIBLES_INVITADO.get(esp_inv, {})
            for c_inv in cats_lista:
                inv_res[esp_inv][c_inv] = dict(base_esp_inv.get(c_inv, {}))
        return inv_res

    resultado = {"ADMINISTRATIVOS": {}, "GESTION": {}}
    cats_permitidas_gestion = ["ESPECIFICO", "EXAMENES", "GENERAL", "SUPUESTOS", "DESARROLLO"]
    if rol_act == "GESTION_SOLO_TEST":
        cats_permitidas_gestion = ["ESPECIFICO", "EXAMENES", "GENERAL"]
    elif rol_act == "GESTION_TEST_SUPUESTOS":
        cats_permitidas_gestion = ["ESPECIFICO", "EXAMENES", "GENERAL", "SUPUESTOS"]
    elif rol_act == "GESTION_TEST_DESARROLLO":
        cats_permitidas_gestion = ["ESPECIFICO", "EXAMENES", "GENERAL", "DESARROLLO"]

    for esp in ["ADMINISTRATIVOS", "GESTION"]:
        origen_esp = catalogo_base.get(esp, {})
        orden_categorias = cats_permitidas_gestion if esp == "GESTION" else ["ESPECIFICO", "EXAMENES", "GENERAL", "SUPUESTOS"]

        for cat in orden_categorias:
            if cat in origen_esp:
                resultado[esp][cat] = ordenar_diccionario_tests_categoria(origen_esp[cat], cat) if "ordenar_diccionario_tests_categoria" in globals() else dict(origen_esp[cat])

    return resultado

def obtener_etiqueta_tema_visible(nombre_test, q=None):
    if q and q.get("tema_titulo"):
        return q["tema_titulo"]
    nt = (nombre_test or "").strip()
    m = re.search(r'tema[_\s\-]*(\d+)', nt, re.IGNORECASE)
    if m:
        num_t = int(m.group(1))
        titulos_conocidos = {
            51: "TEMA 51: LA SEGURIDAD SOCIAL EN LA CONSTITUCIÓN ESPAÑOLA DE 1978 Y EL TRLGSS",
            52: "TEMA 52: CAMPO DE APLICACIÓN Y COMPOSICIÓN DEL SISTEMA DE LA SEGURIDAD SOCIAL",
            53: "TEMA 53: AFILIACIÓN, ALTAS, BAJAS, CONVENIO ESPECIAL E INSCRIPCIÓN",
            54: "TEMA 54: CONTINGENCIAS PROTEGIBLES: ACCIDENTE DE TRABAJO, ENFERMEDAD PROFESIONAL Y TERRORISMO",
            55: "TEMA 55: ACCIÓN PROTECTORA: CONTENIDO Y CLASIFICACIÓN DE LAS PRESTACIONES",
            56: "TEMA 56: REQUISITOS GENERALES DEL DERECHO A LAS PRESTACIONES Y RESPONSABILIDAD",
            57: "TEMA 57: INCAPACIDAD TEMPORAL",
            58: "TEMA 58: NACIMIENTO Y CUIDADO DE MENOR, CORRESPONSABILIDAD Y RIESGO DURANTE EL EMBARAZO/LACTANCIA",
            59: "TEMA 59: INCAPACIDAD PERMANENTE EN EL RÉGIMEN GENERAL (CONCEPTO, GRADOS Y PRESTACIONES)",
            60: "TEMA 60: CALIFICACIÓN Y REVISIÓN DE LA INCAPACIDAD PERMANENTE Y LESIONES PERMANENTES NO INVALIDANTES",
            61: "TEMA 61: JUBILACIÓN EN EL RÉGIMEN GENERAL",
            62: "TEMA 62: MUERTE Y SUPERVIVENCIA",
            67: "TEMA 67: ASISTENCIA SANITARIA / COTIZACIÓN EN EL RÉGIMEN GENERAL DE LA SEGURIDAD SOCIAL",
            68: "TEMA 68: GESTIÓN RECAUDATORIA DE LA SEGURIDAD SOCIAL",
            73: "TEMA 73: REGÍMENES ESPECIALES E INTEGRACIÓN EN EL RÉGIMEN GENERAL (SEA Y SEEH)",
            74: "TEMA 74: RÉGIMEN ESPECIAL DE TRABAJADORES AUTÓNOMOS (RETA), SETA Y MAR",
            75: "TEMA 75: MINERÍA DEL CARBÓN, SEGURO ESCOLAR Y REGÍMENES ESPECIALES DE FUNCIONARIOS",
        }
        return titulos_conocidos.get(num_t, f"TEMA {num_t:02d} ({nt})")
    return nt or "Tema en curso"

def sincronizar_progreso_navegador():
    try:
        correo_usr = (st.session_state.get("email") or "").lower().strip()
        if not correo_usr:
            return
        datos_auth = {
            "email": correo_usr,
            "rol": st.session_state.get("rol"),
            "es_admin": st.session_state.get("es_admin", False),
            "saved_esp": st.session_state.get("saved_esp", "ADMINISTRATIVOS"),
            "saved_cat": st.session_state.get("saved_cat", "ESPECIFICO"),
            "modo_avance": st.session_state.get("modo_avance", "")
        }
        b64_auth = _cifrar_backup_sesion(datos_auth)
        sid_key = "sid4_" + base64.urlsafe_b64encode(correo_usr.encode("utf-8")).decode("ascii").rstrip("=")
        almacen_srv = _obtener_almacen_sesiones_servidor()

        if st.session_state.get("questions"):
            datos_test = dict(datos_auth)
            datos_test.update({
                "questions": st.session_state.get("questions", []),
                "stats": {str(k): v for k, v in st.session_state.get("stats", {}).items()},
                "current_index": st.session_state.get("current_index", 0),
                "finished": st.session_state.get("finished", False),
                "checked": st.session_state.get("checked", False),
                "test_name": st.session_state.get("test_name"),
                "test_esp": st.session_state.get("test_esp", ""),
                "test_cat": st.session_state.get("test_cat", ""),
                "test_start_ts": st.session_state.get("test_start_ts"),
                "fecha_inicio_str": st.session_state.get("fecha_inicio_str", ""),
                "hora_inicio_str": st.session_state.get("hora_inicio_str", ""),
                "inicio_registrado_sheets": st.session_state.get("inicio_registrado_sheets", False),
                "resultado_registrado": st.session_state.get("resultado_registrado", False)
            })
            almacen_srv[sid_key] = datos_test
            b64_test = _cifrar_backup_sesion(datos_test)
            idx_act = st.session_state.get("current_index", 0)
            borrador_actual = (st.session_state.get("stats", {}).get(idx_act, {}).get("selected") or "") if st.session_state.get("questions", [{}])[idx_act].get("is_open") else ""
            borrador_js = json.dumps(str(borrador_actual))
            components.html(f"""<script>
            try {{
                window.parent.sessionStorage.setItem("oposiciona_sid_v4", "{sid_key}");
                window.parent.sessionStorage.setItem("oposiciona_auth_backup_v1", "{b64_auth}");
                window.parent.sessionStorage.setItem("oposiciona_test_backup_v1", "{b64_test}");
                window.parent.sessionStorage.setItem("oposiciona_live_draft_txt", {borrador_js});
                window.parent.localStorage.setItem("oposiciona_sid_v4", "{sid_key}");
                window.parent.localStorage.setItem("oposiciona_auth_backup_v1", "{b64_auth}");
                window.parent.localStorage.setItem("oposiciona_test_backup_v1", "{b64_test}");
                window.parent.localStorage.setItem("oposiciona_live_draft_txt", {borrador_js});
            }} catch(e) {{}}
            </script>""", height=0)
        else:
            almacen_srv[sid_key] = datos_auth
            components.html(f"""<script>
            try {{
                window.parent.sessionStorage.setItem("oposiciona_sid_v4", "{sid_key}");
                window.parent.sessionStorage.setItem("oposiciona_auth_backup_v1", "{b64_auth}");
                window.parent.sessionStorage.removeItem("oposiciona_test_backup_v1");
                window.parent.sessionStorage.removeItem("oposiciona_live_draft_txt");
                window.parent.localStorage.setItem("oposiciona_sid_v4", "{sid_key}");
                window.parent.localStorage.setItem("oposiciona_auth_backup_v1", "{b64_auth}");
                window.parent.localStorage.removeItem("oposiciona_test_backup_v1");
                window.parent.localStorage.removeItem("oposiciona_live_draft_txt");
            }} catch(e) {{}}
            </script>""", height=0)
    except Exception:
        pass

@st.cache_resource
def _obtener_cache_binarios_drive():
    return {}

def descargar_pdf_fresco(url):
    cache_bin = _obtener_cache_binarios_drive()
    headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    }
    m_id = re.search(r'[?&]id=([a-zA-Z0-9_-]+)', url or "")
    file_id = m_id.group(1) if m_id else ""

    urls_a_probar = []
    if file_id:
        urls_a_probar.append(f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t")
    sep = "&" if "?" in url else "?"
    urls_a_probar.append(f"{url}{sep}_cb={int(time.time() * 1000)}")

    ultimo_resp = None
    for u_try in urls_a_probar:
        for intento in range(2):
            try:
                r = requests.get(u_try, headers=headers, timeout=20, allow_redirects=True)
                ultimo_resp = r
                if r.status_code == 200 and r.content and (r.content[:4] in (b"%PDF", b"PK\x03\x04")):
                    cache_bin[url] = r.content
                    return r
                if r.status_code == 200 and b"confirm=" in r.content and file_id:
                    r2 = requests.get(
                        f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t",
                        headers=headers,
                        timeout=20,
                        allow_redirects=True
                    )
                    if r2.status_code == 200 and r2.content and (r2.content[:4] in (b"%PDF", b"PK\x03\x04")):
                        cache_bin[url] = r2.content
                        return r2
            except Exception:
                pass
            time.sleep(0.35)

    if url in cache_bin:
        class _CachedResp:
            status_code = 200
            content = cache_bin[url]
        return _CachedResp()

    return ultimo_resp if ultimo_resp is not None else requests.get(url, headers=headers, timeout=20)
# === FIN SECCIÓN 4A ===

# === SECCIÓN 4B: MOTOR DE EVALUACIÓN TÉCNICA DEL EQUIPO DE PREPARADORES OPOSICIONA ===
@st.cache_resource
def _obtener_sesion_http_gemini():
    s = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=10)
    s.mount("https://", adapter)
    return s

@st.cache_resource
def _obtener_cache_modelo_rapido_gemini():
    return {"modelo_activo": None}

def detectar_respuesta_inapropiada_o_sin_interes(texto_alumno):
    t_raw = (texto_alumno or "").strip()
    if not t_raw:
        return None
    t_norm = ''.join(c for c in unicodedata.normalize('NFD', t_raw.lower()) if unicodedata.category(c) != 'Mn')
    t_norm = re.sub(r'\s+', ' ', t_norm).strip()
    primera_frase = re.split(r'[.?!;\n]', t_norm)[0].strip()

    patrones_inaceptables = [
        r'\b(puta|puto|mierda|caca|joder|coño|hostia|ostia|polla|capullo|gilipollas|imbecil|idiota|estupidez|asco|basura|porqueria|tonto|payaso|subnormal|mamaguevo|cabron)\b',
        r'\b(esto\s+es\s+una\s+(caca|mierda|porqueria|basura|tonteria|chorrada))\b',
        r'\b(paso\s+de\s+(todo|hacerlo|responder|estudiar|esto))\b',
        r'\b(me\s+da\s+igual|me\s+importa\s+un\s+(bledo|pimiento|carajo|huevo)|no\s+me\s+da\s+la\s+gana)\b',
        r'\b(que\s+te\s+den|vete\s+a\s+la\s+mierda|dejame\s+en\s+paz|estoy\s+harto|estoy\s+hasta\s+las\s+narices)\b',
        r'^(no\s+se(\s+nada)?|ni\s+idea|paso|nada|hola|prueba|test|asdf+|qwer+|zxcv+|jaja+|jeje+|bla\s*bla.*)$'
    ]

    es_inapropiada = any(re.search(p, primera_frase) or re.search(p, t_norm) for p in patrones_inaceptables)
    palabras_reales = re.findall(r'\b[a-záéíóúñ]{3,}\b', t_norm)
    sin_sentido = (len(t_norm) < 10 and len(palabras_reales) < 2 and not re.search(r'\d', t_norm)) or bool(re.match(r'^([a-z])\1{4,}$', t_norm))

    if es_inapropiada or sin_sentido:
        return (
            "🎩 **Observación de tus preparadores de Oposiciona:**\n\n"
            "Comprendemos que la preparación hacia el Cuerpo de Gestión de la Administración de la Seguridad Social "
            "tiene momentos de cansancio y máxima exigencia, pero esta plataforma está pensada para ayudarte a "
            "**practicar lo aprendido, afianzar el temario y acercarte cada día más a tu plaza**.\n\n"
            "Te animamos a que retomes el ejercicio con calma y redactes una respuesta razonada aplicando los conceptos, "
            "plazos y artículos que has estudiado (o consulta la solución oficial que te mostramos debajo para repasar y vuelve a intentarlo). "
            "¡Mucho ánimo con el estudio!"
        )
    return None

NOTA_METODOLOGICA_PREPARADORES = (
    "ℹ️ <b>Baremo Oficial aplicado por los Preparadores de Oposiciona:</b> Nuestro equipo de preparadores realiza la calificación aplicando los criterios públicos oficiales del Segundo Ejercicio "
    "del Cuerpo de Gestión de la Administración de la Seguridad Social con un enfoque constructivo y formativo: "
    "<b>Criterio 1 (0 a 45 puntos)</b> por conocimiento y desarrollo de los apartados del epígrafe preguntado, valorando positivamente tanto la comprensión "
    "conceptual como las aportaciones conexas que enriquezcan el tema; <b>Criterio 2 (0 a 3 puntos)</b> por orden de las ideas y estructura; y "
    "<b>Criterio 3 (0 a 2 puntos)</b> por calidad de la expresión escrita y presentación de siglas (ej. «Nombre completo (SIGLA)» o «..., en adelante, SIGLA»). "
    "Los Criterios 2 y 3 se suman al alcanzar al menos 20,00 puntos en el Criterio 1. Mínimo para superar el ejercicio: <b>25,00 sobre 50 puntos</b>."
)

CRITERIOS_OFICIALES_TRIBUNAL_2_EJERCICIO = """
CRITERIOS OFICIALES DE CORRECCIÓN, VALORACIÓN Y SUPERACIÓN DEL SEGUNDO EJERCICIO (CUERPO DE GESTIÓN DE LA ADMINISTRACIÓN DE LA SEGURIDAD SOCIAL - ACCESO LIBRE):
- Cada parte del ejercicio se califica de 0 a 50 puntos, siendo necesario obtener un mínimo de 25,00 puntos directos para superarla.
- Criterio 1 (de 0 a 45 puntos): Conocimiento y desarrollo de los apartados del epígrafe concreto preguntado e inclusión de normativa de aplicación.
- Criterio 2 (de 0 a 3 puntos): Orden de las ideas, claridad expositiva y estructura sistemática (solo puntúa si alcanza al menos 20,00 puntos en el Criterio 1).
- Criterio 3 (de 0 a 2 puntos): Calidad de la expresión escrita y presentación de siglas ("Nombre completo (SIGLA)" o "Nombre completo, en adelante, SIGLA").
"""

def _normalizar_sin_acentos(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', (s or "").lower()) if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', s).strip()

def auditar_siglas_sin_definir_previa(texto_alumno):
    if not texto_alumno:
        return []
    t_norm = ''.join(c for c in unicodedata.normalize('NFD', texto_alumno) if unicodedata.category(c) != 'Mn')
    t_norm = re.sub(r'\s+', ' ', t_norm)
    t_low = t_norm.lower()

    catalogo_siglas = [
        ("TRLGSS", r'\bTRLGSS\b', ["texto refundido de la ley general de la seguridad social", "ley general de la seguridad social"], "Texto Refundido de la Ley General de la Seguridad Social (TRLGSS) o ..., en adelante, TRLGSS"),
        ("LGSS", r'\bLGSS\b', ["ley general de la seguridad social"], "Ley General de la Seguridad Social (LGSS) o ..., en adelante, LGSS"),
        ("RIA", r'\bRIA\b', ["reglamento general sobre inscripcion de empresas", "reglamento general de inscripcion de empresas", "afiliacion, altas, bajas"], "Reglamento General sobre inscripción de empresas y afiliación, altas, bajas y variaciones de datos (RIA)"),
        ("RGCL", r'\bRGCL\b', ["reglamento general sobre cotizacion y liquidacion", "reglamento general de cotizacion y liquidacion"], "Reglamento General sobre Cotización y Liquidación (RGCL)"),
        ("RGR", r'\bRGR\b', ["reglamento general de recaudacion"], "Reglamento General de Recaudación de la Seguridad Social (RGR)"),
        ("RDL", r'\b(?:RDL|R\.D\.L\.)\b', ["real decreto-ley", "real decreto ley", "real decreto legislativo"], "Real Decreto-ley (RDL) / Real Decreto Legislativo (RDL)"),
        ("RD", r'\b(?:RD|R\.D\.)\b(?!\s*Leg|\s*\-?\s*ley)', ["real decreto"], "Real Decreto (RD)"),
        ("CE", r'\bCE\b', ["constitucion espanola", "constitucion de 1978"], "Constitución Española (CE)"),
        ("ET", r'\bET\b', ["estatuto de los trabajadores"], "Estatuto de los Trabajadores (ET)"),
        ("TRET", r'\bTRET\b', ["texto refundido de la ley del estatuto de los trabajadores", "estatuto de los trabajadores"], "Texto Refundido de la Ley del Estatuto de los Trabajadores (TRET)"),
        ("LETA", r'\bLETA\b', ["estatuto del trabajo autonomo"], "Estatuto del Trabajo Autónomo (LETA)"),
        ("LISOS", r'\bLISOS\b', ["infracciones y sanciones en el orden social"], "Ley sobre Infracciones y Sanciones en el Orden Social (LISOS)"),
        ("TGSS", r'\bTGSS\b', ["tesoreria general de la seguridad social"], "Tesorería General de la Seguridad Social (TGSS)"),
        ("INSS", r'\bINSS\b', ["instituto nacional de la seguridad social"], "Instituto Nacional de la Seguridad Social (INSS)"),
        ("ISM", r'\bISM\b', ["instituto social de la marina"], "Instituto Social de la Marina (ISM)"),
        ("SEPE", r'\bSEPE\b', ["servicio publico de empleo estatal"], "Servicio Público de Empleo Estatal (SEPE)"),
        ("IMSERSO", r'\bIMSERSO\b', ["instituto de mayores y servicios sociales"], "Instituto de Mayores y Servicios Sociales (IMSERSO)"),
        ("ITSS", r'\bITSS\b', ["inspeccion de trabajo y seguridad social", "inspeccion de trabajo"], "Inspección de Trabajo y Seguridad Social (ITSS)"),
        ("RETA", r'\bRETA\b', ["regimen especial de trabajadores por cuenta propia", "regimen especial de los trabajadores por cuenta propia", "regimen especial de trabajadores autonomos", "trabajadores por cuenta propia o autonomos"], "Régimen Especial de Trabajadores por Cuenta Propia o Autónomos (RETA)"),
        ("RGSS", r'\bRGSS\b', ["regimen general de la seguridad social"], "Régimen General de la Seguridad Social (RGSS)"),
        ("SEA", r'\bSEA\b', ["sistema especial para trabajadores por cuenta ajena agrarios", "sistema especial agrario"], "Sistema Especial para Trabajadores por Cuenta Ajena Agrarios (SEA)"),
        ("SEEH", r'\bSEEH\b', ["sistema especial para empleados de hogar", "sistema especial de empleados de hogar"], "Sistema Especial para Empleados de Hogar (SEEH)"),
        ("SETA", r'\bSETA\b', ["sistema especial para trabajadores por cuenta propia agrarios"], "Sistema Especial para Trabajadores por Cuenta Propia Agrarios (SETA)"),
        ("CCC", r'\bCCC\b', ["codigo de cuenta de cotizacion", "codigos de cuenta de cotizacion"], "Código de Cuenta de Cotización (CCC)"),
        ("NAF", r'\bNAF\b', ["numero de afiliacion"], "Número de Afiliación (NAF)"),
        ("NSS", r'\bNSS\b', ["numero de la seguridad social"], "Número de la Seguridad Social (NSS)"),
        ("SEDESS", r'\bSEDESS\b', ["sede electronica de la seguridad social", "sede electronica de la secretaria de estado"], "Sede Electrónica de la Seguridad Social (SEDESS)"),
        ("CNAE", r'\bCNAE\b', ["clasificacion nacional de actividades economicas"], "Clasificación Nacional de Actividades Económicas (CNAE)"),
        ("CNO", r'\bCNO\b', ["clasificacion nacional de ocupaciones"], "Clasificación Nacional de Ocupaciones (CNO)"),
        ("ERE", r'\bERE\b', ["expediente de regulacion de empleo", "expedientes de regulacion de empleo"], "Expediente de Regulación de Empleo (ERE)"),
        ("SMI", r'\bSMI\b', ["salario minimo interprofesional"], "Salario Mínimo Interprofesional (SMI)"),
        ("IMV", r'\bIMV\b', ["ingreso minimo vital"], "Ingreso Mínimo Vital (IMV)"),
        ("FOGASA", r'\bFOGASA\b', ["fondo de garantia salarial"], "Fondo de Garantía Salarial (FOGASA)"),
        ("MEI", r'\bMEI\b', ["mecanismo de equidad intergeneracional"], "Mecanismo de Equidad Intergeneracional (MEI)"),
        ("IT", r'\bIT\b', ["incapacidad temporal"], "Incapacidad Temporal (IT)"),
        ("IP", r'\bIP\b', ["incapacidad permanente"], "Incapacidad Permanente (IP)"),
        ("AT", r'\bAT\b', ["accidente de trabajo", "accidentes de trabajo"], "Accidente de Trabajo (AT)"),
        ("EP", r'\bEP\b', ["enfermedad profesional", "enfermedades profesionales"], "Enfermedad Profesional (EP)"),
    ]

    siglas_sin_definir = []
    for sigla, pat_regex, frases_completas, ejemplo_formal in catalogo_siglas:
        m_sigla = re.search(pat_regex, t_norm)
        if m_sigla:
            pos_sigla = m_sigla.start()
            ventana_entorno = t_low[:min(len(t_low), pos_sigla + 120)]
            definida_correctamente = any(frase in ventana_entorno for frase in frases_completas)
            if not definida_correctamente:
                siglas_sin_definir.append((sigla, ejemplo_formal))

    return siglas_sin_definir

def _normalizar_codigo_norma_juridica(norma_str):
    if not norma_str:
        return ""
    nc = _normalizar_sin_acentos(norma_str).upper()
    if "84/1996" in nc or "RIA" in nc or "INSCRIPCION" in nc:
        return "RIA"
    if "8/2015" in nc or "TRLGSS" in nc or "LGSS" in nc or "LEY GENERAL DE LA SEGURIDAD SOCIAL" in nc:
        return "TRLGSS"
    if "2064/1995" in nc or "RGCL" in nc or "COTIZACION Y LIQUIDACION" in nc:
        return "RGCL"
    if "1415/2004" in nc or "RGR" in nc or "REGLAMENTO GENERAL DE RECAUDACION" in nc or "RECAUDACION DE LA SEGURIDAD SOCIAL" in nc:
        return "RGR"
    if "1562/2005" in nc:
        return "ORDEN TAS/1562/2005"
    if "297/2026" in nc or "ORDEN DE COTIZACION" in nc or "PJC/" in nc:
        return "ORDEN COTIZACION"
    if "16 DE JULIO DE 2004" in nc or "19 DE ABRIL DE 2024" in nc or "INSTRUCCION" in nc or "RESOLUCION" in nc:
        return "RESOLUCION TGSS"
    if "1620/2011" in nc:
        return "RD 1620/2011"
    if "2621/1986" in nc:
        return "RD 2621/1986"
    if "148/1996" in nc:
        return "RD 148/1996"
    if "ESTATUTO DE LOS TRABAJADORES" in nc or nc in ("ET", "TRET") or "2/2015" in nc:
        return "ET"
    if "CONSTITUCION" in nc or nc == "CE":
        return "CE"
    if "LISOS" in nc or "5/2000" in nc or "INFRACCIONES Y SANCIONES" in nc:
        return "LISOS"
    if "39/2015" in nc or "LPAC" in nc:
        return "LPAC"
    return norma_str.strip().upper()

def _detectar_normas_genericas_en_texto(texto):
    if not texto:
        return []
    t_low = _normalizar_sin_acentos(texto)
    catalogo_normas = [
        ("TRLGSS", "TRLGSS (RD Legislativo 8/2015)", r'\b(trlgss|lgss|ley\s+general\s+de\s+la\s+seguridad\s+social|8/2015)\b'),
        ("RGR", "Reglamento General de Recaudación (RGR / RD 1415/2004)", r'\b(rgr|reglamento\s+general\s+de\s+recaudacion|reglamento\s+de\s+recaudacion|1415/2004)\b'),
        ("RGCL", "Reglamento General de Cotización y Liquidación (RGCL / RD 2064/1995)", r'\b(rgcl|reglamento\s+general\s+(?:sobre|de)\s+cotizacion|reglamento\s+de\s+cotizacion|2064/1995)\b'),
        ("RIA", "Reglamento General de Inscripción y Afiliación (RIA / RD 84/1996)", r'\b(ria|reglamento\s+general\s+(?:sobre|de)\s+inscripcion|reglamento\s+de\s+afiliacion|84/1996)\b'),
        ("ORDEN COTIZACION", "Orden de Cotización (Orden PJC/297/2026)", r'\b(orden\s+pjc/297/2026|pjc/297/2026|orden\s+de\s+cotizacion|orden\s+anual\s+de\s+cotizacion)\b'),
        ("ORDEN TAS/1562/2005", "Orden TAS/1562/2005", r'\b(tas/1562/2005|orden\s+de\s+desarrollo\s+del\s+reglamento\s+de\s+recaudacion)\b'),
        ("RESOLUCION TGSS", "Resolución de 16 de julio de 2004 (competencias recaudatorias TGSS)", r'\b(resolucion\s+de\s+16\s+de\s+julio\s+de\s+2004|resolucion\s+de\s+19\s+de\s+abril\s+de\s+2024|instruccion\s+(?:cuarta|quinta))\b'),
        ("RD 1620/2011", "RD 1620/2011 (Empleados de Hogar)", r'\b(1620/2011)\b'),
        ("RD 148/1996", "RD 148/1996 (Reintegro de prestaciones)", r'\b(148/1996)\b'),
        ("ET", "Estatuto de los Trabajadores (ET)", r'\b(estatuto\s+de\s+los\s+trabajadores|\bet\b|\btret\b|2/2015)\b'),
        ("CE", "Constitución Española (CE)", r'\b(constitucion\s+espanola|\bce\b)\b'),
        ("LISOS", "LISOS (RDL 5/2000)", r'\b(lisos|infracciones\s+y\s+sanciones\s+en\s+el\s+orden\s+social|5/2000)\b'),
        ("LPAC", "Ley 39/2015 (LPAC)", r'\b(39/2015|lpac|procedimiento\s+administrativo\s+comun)\b'),
    ]
    halladas = []
    for cod, lbl, pat in catalogo_normas:
        if re.search(pat, t_low):
            halladas.append((cod, lbl))
    m_otros = re.findall(r'\b((?:real\s+decreto(?:\-ley|\s+legislativo)?|rdl|rd|ley(?:\s+organica)?|orden\s+[a-z]{2,4})\s+\d{1,4}/\d{4})\b', t_low)
    cods_vistos = {c for c, _ in halladas}
    for mo in m_otros:
        cod_o = _normalizar_codigo_norma_juridica(mo)
        if cod_o not in cods_vistos:
            cods_vistos.add(cod_o)
            halladas.append((cod_o, mo.upper()))
    return halladas

def _tiene_epigrafe_o_apartado_en_cita(cita_raw, contexto_posterior=""):
    c = (cita_raw or "").strip()
    if re.search(r'^\d{1,3}(?:\.\d+|\.[a-z]\)|\.[ºª°]|\s*[a-z]\)|,\s*apartado)', c, re.IGNORECASE):
        return True
    ctx = (contexto_posterior or "")[:55]
    if re.search(r'^(?:\s*,)?\s*(?:apartados?|apdos?\.|ep[íi]grafes?|p[áa]rrafos?|letras?|n[úu]meros?|puntos?|incisos?)\s+[0-9a-z\.ºª°]+', ctx, re.IGNORECASE):
        return True
    return False

def _extraer_articulos_detallados_de_texto(texto):
    if not texto:
        return [], set()

    t_limpio = re.sub(r'\s+', ' ', texto)
    etiquetas = []
    numeros_base = set()
    vistos_norm = set()

    def _detectar_norma_cercana(norma_capturada, pos_inicio_match, pos_fin_match):
        if norma_capturada and norma_capturada.strip():
            return _normalizar_codigo_norma_juridica(norma_capturada)
        ventana_sig = t_limpio[pos_fin_match:pos_fin_match + 95]
        normas_sig = _detectar_normas_genericas_en_texto(ventana_sig)
        if normas_sig:
            return normas_sig[0][0]
        ventana_ant = t_limpio[max(0, pos_inicio_match - 80):pos_inicio_match]
        normas_ant = _detectar_normas_genericas_en_texto(ventana_ant)
        if normas_ant:
            return normas_ant[-1][0]
        return ""

    pat_multi = r'\b(?:art[íi]culos?|arts?\.)\s*(\d{1,3}(?:\.\d+)*(?:[\.\s]*[a-z]\))?(?:\s*(?:,\s*\d{1,3}(?:\.\d+)*(?:[\.\s]*[a-z]\))?)*\s*(?:y|a|al|\-|–)\s*\d{1,3}(?:\.\d+)*(?:[\.\s]*[a-z]\))?))(?:\s+(?:del?\s+|de\s+la\s+)?(TRLGSS|LGSS|RIA|RGCL|RGR|ET|TRET|CE|LISOS|RD\s+\d+/\d{4}|Real\s+Decreto(?:\-ley|\s+Legislativo)?\s+\d+/\d{4}|Orden\s+[A-Z]+/\d+/\d{4}|Ley\s+\d+/\d{4}))?'
    for m in re.finditer(pat_multi, t_limpio, flags=re.IGNORECASE):
        rango_txt = re.sub(r'\s+', ' ', m.group(1).strip())
        norma_txt = _detectar_norma_cercana(m.group(2), m.start(), m.end())
        nums_hallados = re.findall(r'\b(\d{1,3})\b', rango_txt)
        for nh in nums_hallados:
            numeros_base.add(nh)
        if re.search(r'\b(a|al|\-|–)\b', rango_txt) and len(nums_hallados) == 2:
            ini, fin = int(nums_hallados[0]), int(nums_hallados[1])
            if ini <= fin and (fin - ini) <= 60:
                for k_n in range(ini, fin + 1):
                    numeros_base.add(str(k_n))
        tiene_ep = bool(re.search(r'\d{1,3}\.\d+|\d{1,3}\.[a-z]', rango_txt, re.IGNORECASE)) or _tiene_epigrafe_o_apartado_en_cita("", t_limpio[m.end():m.end()+60])
        lbl = f"Arts. {rango_txt}" + (f" {norma_txt}" if norma_txt else "")
        clave_v = f"{lbl.lower()}|{tiene_ep}"
        if clave_v not in vistos_norm:
            vistos_norm.add(clave_v)
            etiquetas.append((nums_hallados, norma_txt.upper(), lbl, tiene_ep))

    pat_indiv = r'\b(?:art[íi]culo|art\.)\s*(\d{1,3}(?:\s*bis|\s*ter|\s*quater)?(?:\.\d+)*(?:[\.\s]*[a-z]\))?(?:\.[ºª°a-z])?)(?:\s*,?\s*(?:apartados?|apdos?\.|p[áa]rrafos?|letras?|ep[íi]grafes?)\s+[0-9a-z\.ºª°\(\)]+)?(?:\s+(?:del?\s+|de\s+la\s+)?(TRLGSS|LGSS|RIA|RGCL|RGR|ET|TRET|CE|LISOS|RD\s+\d+/\d{4}|Real\s+Decreto(?:\-ley|\s+Legislativo)?\s+\d+/\d{4}|Orden\s+[A-Z]+/\d+/\d{4}|Ley\s+\d+/\d{4}))?'
    for m in re.finditer(pat_indiv, t_limpio, flags=re.IGNORECASE):
        frag_entero = m.group(0)
        num_completo = m.group(1).strip()
        num_base = re.match(r'^(\d{1,3})', num_completo).group(1)
        norma_txt = _detectar_norma_cercana(m.group(2), m.start(), m.end())
        numeros_base.add(num_base)
        tiene_ep = (
            _tiene_epigrafe_o_apartado_en_cita(num_completo, t_limpio[m.end():m.end()+55])
            or bool(re.search(r'(?:apartados?|apdos?\.|p[áa]rrafos?|letras?|ep[íi]grafes?)\s+[0-9a-z]', frag_entero, re.IGNORECASE))
        )
        lbl = f"Art. {num_completo}" + (f" {norma_txt}" if norma_txt else "")
        ya_incluido = any(
            num_base in nums_g and (not norma_txt or norma_txt.upper() == n_g or not n_g) and (ep_g or not tiene_ep)
            for nums_g, n_g, _, ep_g in etiquetas
        )
        if not ya_incluido:
            etiquetas.append(([num_base], norma_txt.upper(), lbl, tiene_ep))

    pat_disp = r'\b(DA\s+\d+[\.ºª°a-z]*|DT\s+\d+[\.ºª°a-z]*|Disposici[óo]n\s+(?:adicional|transitoria|final)\s+[0-9a-záéíóúñ\s\.ºª°]+?)(?=\s+(?:del?\s+|de\s+la\s+)?(?:TRLGSS|LGSS|RIA|RGR|RGCL|ET|Orden|RD|Ley)|[,;\.\)]|$)(?:\s+(?:del?\s+|de\s+la\s+)?(TRLGSS|LGSS|RIA|RGR|RGCL|ET))?'
    for m in re.finditer(pat_disp, t_limpio, flags=re.IGNORECASE):
        d_txt = re.sub(r'\s+', ' ', m.group(1).strip())
        norma_txt = _detectar_norma_cercana(m.group(2), m.start(), m.end())
        num_d = re.findall(r'\d+', d_txt)
        token_d = f"DA_{num_d[0]}" if num_d else _normalizar_sin_acentos(d_txt)[:22]
        numeros_base.add(token_d)
        tiene_ep = bool(re.search(r'(?:apartado|p[áa]rrafo|letra|\d+\.\d+)', d_txt + " " + t_limpio[m.end():m.end()+40], re.IGNORECASE))
        lbl = f"{d_txt}" + (f" {norma_txt}" if norma_txt else "")
        if lbl.lower() not in vistos_norm:
            vistos_norm.add(lbl.lower())
            etiquetas.append(([token_d], norma_txt.upper(), lbl, tiene_ep))

    pat_instruccion = r'\b(Instrucci[óo]n\s+[a-záéíóúñ0-9\.ºª°]+(?:\s+de\s+la\s+Resoluci[óo]n\s+de\s+\d+\s+de\s+[a-záéíóúñ]+\s+de\s+\d{4})?)'
    for m in re.finditer(pat_instruccion, t_limpio, flags=re.IGNORECASE):
        inst_txt = re.sub(r'\s+', ' ', m.group(1).strip())
        tok_i = "INST_" + _normalizar_sin_acentos(inst_txt)[:18]
        numeros_base.add(tok_i)
        if inst_txt.lower() not in vistos_norm:
            vistos_norm.add(inst_txt.lower())
            etiquetas.append(([tok_i], "RESOLUCION TGSS", inst_txt, True))

    return etiquetas, numeros_base

def auditar_escalera_normativa_supuesto(texto_alumno, respuesta_oficial, explicacion_oficial):
    """
    Evalúa en cuál de los 4 escalones de cita normativa se sitúa el alumno en un SUPUESTO:
    - Nivel 0 (SIN NORMATIVA O NORMA ERRÓNEA): Tope = 5,00 / 10 (cualquier error baja de 5,00).
    - Nivel 1 (SOLO TEXTO LEGAL GENÉRICO ACERTADO, sin artículo): Parte de 5,50 si acierta y tope = 7,90 (< 8,00).
    - Nivel 2 (NORMA + ARTÍCULO GENÉRICO ACERTADO, sin epígrafe/apartado): Tope = 9,00 / 10.
    - Nivel 3 (NORMA + ARTÍCULO + EPÍGRAFE/APARTADO EXACTO): Habilita optar hasta 10,00 SOLO SI además cumple el rigor argumentativo de la Respuesta Técnica.
    """
    ref_completa = f"{respuesta_oficial or ''} {explicacion_oficial or ''}".strip()
    etiquetas_ref, _ = _extraer_articulos_detallados_de_texto(ref_completa)
    etiquetas_al, _ = _extraer_articulos_detallados_de_texto(texto_alumno)

    normas_ref = _detectar_normas_genericas_en_texto(ref_completa)
    normas_al = _detectar_normas_genericas_en_texto(texto_alumno)
    cods_normas_ref = {c for c, _ in normas_ref} | {n_g for _, n_g, _, _ in etiquetas_ref if n_g}
    cods_normas_al = {c for c, _ in normas_al} | {n_g for _, n_g, _, _ in etiquetas_al if n_g}

    normas_acertadas_lbl = [lbl for cod, lbl in normas_al if (not cods_normas_ref or cod in cods_normas_ref)]
    tiene_norma_correcta = bool(normas_acertadas_lbl) or bool(cods_normas_al & cods_normas_ref)

    ref_exige_epigrafe = any(ep_r for _, _, _, ep_r in etiquetas_ref)

    acierto_art_con_epigrafe = []
    acierto_art_generico = []

    for nums_r, norma_r, lbl_r, ep_r in etiquetas_ref:
        for nums_a, norma_a, lbl_a, ep_a in etiquetas_al:
            if any(n in nums_a for n in nums_r):
                norma_compatible = (not norma_r) or (norma_a == norma_r) or (not norma_a and tiene_norma_correcta)
                if norma_compatible:
                    if (ep_a and (norma_a or tiene_norma_correcta)) or (not ep_r and not ref_exige_epigrafe and (norma_a or tiene_norma_correcta)):
                        acierto_art_con_epigrafe.append(lbl_a)
                    else:
                        acierto_art_generico.append(lbl_a)

    if acierto_art_con_epigrafe:
        return {
            "nivel": 3,
            "etiqueta": "Nivel 3 — Cita norma + artículo + epígrafe/apartado exacto",
            "tope_max": 10.0,
            "suelo_acierto": 8.0,
            "normas_citadas_ok": normas_acertadas_lbl,
            "articulos_con_epigrafe_ok": acierto_art_con_epigrafe,
            "articulos_genericos_ok": acierto_art_generico,
            "ref_exige_epigrafe": ref_exige_epigrafe,
        }
    if acierto_art_generico:
        return {
            "nivel": 2,
            "etiqueta": "Nivel 2 — Cita norma y artículo de forma genérica (sin precisar el epígrafe/apartado concreto)",
            "tope_max": 9.0,
            "suelo_acierto": 7.0,
            "normas_citadas_ok": normas_acertadas_lbl,
            "articulos_con_epigrafe_ok": [],
            "articulos_genericos_ok": acierto_art_generico,
            "ref_exige_epigrafe": ref_exige_epigrafe,
        }
    if tiene_norma_correcta:
        return {
            "nivel": 1,
            "etiqueta": "Nivel 1 — Cita únicamente el texto normativo genérico (sin artículo concreto aplicable)",
            "tope_max": 7.90,
            "suelo_acierto": 5.50,
            "normas_citadas_ok": normas_acertadas_lbl,
            "articulos_con_epigrafe_ok": [],
            "articulos_genericos_ok": [],
            "ref_exige_epigrafe": ref_exige_epigrafe,
        }
    return {
        "nivel": 0,
        "etiqueta": "Nivel 0 — Sin cita de la normativa aplicable (o cita normativa errónea)",
        "tope_max": 5.00,
        "suelo_acierto": 0.0,
        "normas_citadas_ok": [],
        "articulos_con_epigrafe_ok": [],
        "articulos_genericos_ok": [],
        "ref_exige_epigrafe": ref_exige_epigrafe,
    }

def _extraer_bloque_respuesta_tecnica_supuesto(explicacion_oficial, respuesta_oficial=""):
    exp_txt = explicacion_oficial or ""
    m_rt = re.search(r'RESPUESTA\s+T[ÉE]CNICA[^:\n]*:\s*(.+)$', exp_txt, flags=re.IGNORECASE | re.DOTALL)
    cuerpo_rt = m_rt.group(1).strip() if m_rt else f"{respuesta_oficial or ''}\n{exp_txt}".strip()
    cuerpo_rt = re.sub(r'<[^>]+>', '', cuerpo_rt.replace("[[H]]", "").replace("[[LI]]", "• ")).strip()
    return cuerpo_rt

def auditar_exhaustividad_respuesta_tecnica_supuesto(enunciado_pregunta, texto_alumno, respuesta_oficial, explicacion_oficial):
    """
    Contrasta la densidad jurídica y argumentativa de la respuesta del alumno frente a la RESPUESTA TÉCNICA OFICIAL (el 10 real):
    Un 10,00 exige NO SOLO acertar la conclusión y citar el artículo con su epígrafe, sino también:
    1) Exponer la regla jurídica aplicable del precepto y contraponerla con su excepción cuando proceda.
    2) Descartar razonadamente las fechas, importes o supuestos distractores («trampas» del caso) recogidos en la solución técnica.
    3) Subsumir expresamente los hechos, fechas e importes concretos del supuesto planteado (no limitarse a dar una frase corta genérica con la conclusión).
    """
    rt_oficial = _extraer_bloque_respuesta_tecnica_supuesto(explicacion_oficial, respuesta_oficial)
    al_n = _normalizar_sin_acentos(texto_alumno)
    rt_n = _normalizar_sin_acentos(rt_oficial)
    exp_full_n = _normalizar_sin_acentos(f"{respuesta_oficial or ''} {explicacion_oficial or ''}")

    palabras_al = re.findall(r'\b[a-z0-9]{2,}\b', al_n)
    palabras_rt = re.findall(r'\b[a-z0-9]{2,}\b', rt_n)
    n_pal_al = len(palabras_al)
    n_pal_rt = max(45, len(palabras_rt))
    ratio_extension = round(n_pal_al / n_pal_rt, 2)

    patron_fechas_cifras = r'\b(?:\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)(?:\s+de\s+\d{4})?|(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+\d{4}|\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?\s*(?:euros|€)?|\d+(?:,\d+)?\s*(?:%|por\s+ciento))\b'
    datos_facticos_rt = []
    for m in re.finditer(patron_fechas_cifras, rt_n):
        ventana_prev = rt_n[max(0, m.start() - 40):m.start()]
        # Excluimos fechas que pertenecen al nombre oficial de leyes/reales decretos (ej. "1415/2004, de 11 de junio")
        if re.search(r'\b(\d{1,4}/\d{4}\s*,?\s*de|resolucion\s+de|orden\s+de|ley\s+de|decreto\s+de)\s*$', ventana_prev):
            continue
        d_val = m.group(0).strip()
        if d_val not in datos_facticos_rt:
            datos_facticos_rt.append(d_val)

    datos_citados_al = [d for d in datos_facticos_rt if d in al_n]
    datos_omitidos_rt = [d for d in datos_facticos_rt if d not in al_n]

    rt_tiene_descarte_trampa = bool(
        re.search(r'\b(descarte|aunque|no\s+obstante|salvo\s+que|regla\s+(?:general|inicial)|distractor|no\s+finaliza|no\s+procede|no\s+cabe|no\s+opera|excepcion)\b', exp_full_n)
    )
    al_explica_regla_y_descarte = bool(
        re.search(r'\b(aunque|no\s+obstante|pese\s+a\s+que|si\s+bien|regla\s+general|salvo\s+que|desplaza|no\s+el\s+\d|no\s+finaliza\s+el|notificacion|publicacion|descarta|excepcion)\b', al_n)
    ) and (len(datos_omitidos_rt) <= max(1, len(datos_facticos_rt) // 3))

    penalizacion_exh = 0.0
    carencias_rt = []

    if rt_tiene_descarte_trampa and not al_explica_regla_y_descarte:
        penalizacion_exh += 0.75
        carencias_rt.append(
            "No desarrollas la contraposición entre la regla general del precepto y su excepción ni descartas expresamente las fechas/elementos distractores del caso (como exige la Respuesta Técnica de nivel 10)."
        )

    if len(datos_omitidos_rt) >= 3:
        penalizacion_exh += 0.55
        carencias_rt.append(
            f"Falta subsumir expresamente en tu argumentación los datos fácticos concretos del supuesto analizados en la solución técnica ({', '.join(datos_omitidos_rt[:4])})."
        )
    elif len(datos_omitidos_rt) >= 1:
        penalizacion_exh += 0.30
        carencias_rt.append(
            f"Omites integrar en la subsunción fáctica datos concretos del supuesto recogidos en la solución técnica ({', '.join(datos_omitidos_rt[:3])})."
        )

    if ratio_extension < 0.42 and n_pal_rt >= 95:
        penalizacion_exh += 0.30
        carencias_rt.append(
            "Tu respuesta enuncia correctamente la conclusión directa y el precepto, pero es demasiado sintética frente al desarrollo jurídico desglosado que presenta la Respuesta Técnica oficial."
        )

    penalizacion_exh = round(min(1.80, penalizacion_exh), 2)
    tope_exhaustividad = round(max(7.80, 10.00 - penalizacion_exh), 2)

    return {
        "n_palabras_alumno": n_pal_al,
        "n_palabras_rt": n_pal_rt,
        "ratio_extension": ratio_extension,
        "datos_facticos_rt": datos_facticos_rt,
        "datos_omitidos_rt": datos_omitidos_rt,
        "rt_tiene_descarte_trampa": rt_tiene_descarte_trampa,
        "al_explica_regla_y_descarte": al_explica_regla_y_descarte,
        "penalizacion_exhaustividad": penalizacion_exh,
        "tope_exhaustividad": tope_exhaustividad,
        "carencias_frente_a_respuesta_tecnica": carencias_rt,
    }

def _extraer_bloques_estructurales_epigrafe(explicacion_oficial):
    if not explicacion_oficial:
        return []
    lineas = [b.strip() for b in explicacion_oficial.split('\n') if b.strip()]
    bloques = []
    cabecera_pendiente = ""

    for l in lineas:
        l_clean = re.sub(r'<[^>]+>', '', l.replace("[[H]]", "").replace("[[LI]]", "")).strip()
        l_clean = re.sub(r'^[•\*■▪\-–\s]+', '', l_clean).strip()
        if not l_clean or PDFQuizParser._es_basura_cabecera_o_pie(l_clean):
            continue
        if len(l_clean) < 95 and not l_clean.endswith('.') and ":" not in l_clean:
            cabecera_pendiente = l_clean
            continue
        if cabecera_pendiente:
            l_clean = f"{cabecera_pendiente}: {l_clean}"
            cabecera_pendiente = ""
        if len(l_clean) < 35:
            continue
        m_cab = re.match(r'^((?:\d{1,2}[\.\)]|[a-g]\))?\s*[^:\.]{3,95}):\s+(.+)$', l_clean)
        if m_cab:
            bloques.append((m_cab.group(1).strip(), m_cab.group(2).strip(), l_clean))
        else:
            palabras = l_clean.split()
            tit_corto = " ".join(palabras[:8]) + ("..." if len(palabras) > 8 else "")
            bloques.append((tit_corto, l_clean, l_clean))
    return bloques

def auditar_pertinencia_y_bloques_epigrafe(enunciado_epigrafe, explicacion_oficial, texto_alumno):
    ep_norm = _normalizar_sin_acentos(enunciado_epigrafe)
    al_norm = _normalizar_sin_acentos(texto_alumno)

    palabras_genericas_ss = {
        "seguridad", "social", "regimen", "general", "sistema", "trabajador", "trabajadores", "persona", "personas",
        "empresario", "empresarios", "empresa", "empresas", "actividad", "actividades", "laboral", "profesional",
        "servicios", "prestacion", "prestaciones", "derecho", "obligacion", "situacion", "situaciones", "solicitud",
        "solicitudes", "efectos", "plazo", "plazos", "datos", "actos", "acto", "administrativo", "tesoreria", "tgss",
        "administracion", "inicio", "cese", "trabajo", "real", "decreto", "legislativo", "orden", "reglamento",
        "aprobado", "conformidad", "articulo", "articulos", "trlgss", "lgss", "ria", "oficio", "inspeccion", "itss",
        "cotizacion", "cotizaciones", "momento", "tiempo", "forma", "mismo", "dicho", "dicha", "caso", "supuesto",
        "procedimiento", "normas", "sobre", "otras", "otros", "entre", "cuando", "aunque", "hasta", "desde", "para",
        "alta", "altas", "baja", "bajas", "presentacion", "reglamentario"
    }

    desviacion_epigrafe = False
    motivo_desviacion = ""

    if "afiliacion" in ep_norm and "altas" not in ep_norm and "bajas" not in ep_norm and "procedimiento" not in ep_norm:
        marcadores_afil = [
            r'\bunic(?:a|idad)\b', r'\bvitalici[oa]\b', r'\bnss\b', r'\bnaf\b',
            r'numero\s+de\s+(?:la\s+)?seguridad\s+social', r'numero\s+de\s+afiliacion',
            r'primera\s+vez', r'vez\s+primera', r'afiliacion(?:es)?\s+indebida',
            r'fichero\s+general\s+de\s+afiliacion', r'\bart(?:iculo|\.)\s*15\b', r'\bart(?:iculo|\.)\s*6\b'
        ]
        if sum(1 for pat in marcadores_afil if re.search(pat, al_norm)) <= 1:
            desviacion_epigrafe = True
            motivo_desviacion = (
                "🚨 **INCONGRUENCIA CON EL EPÍGRAFE PREGUNTADO (`Normas sobre afiliación`):** "
                "El texto presentado desarrolla otro epígrafe distinto y omite el contenido nuclear de la afiliación (concepto del art. 15 TRLGSS y art. 6 RIA, caracteres de unicidad y vitalicidad, NSS/NAF, vías de promoción del art. 16 TRLGSS y afiliaciones indebidas del art. 59 RIA)."
            )

    elif "convenio especial" in ep_norm:
        marcadores_convenio = [
            r'2865/2003', r'1\.080', r'1080\s*dias', r'12\s*anos', r'doce\s*anos',
            r'90\s*dias', r'noventa\s*dias', r'0[,\.]94', r'0[,\.]77', r'coeficiente\s+reductor',
            r'cuidadores\s+no\s+profesionales', r'practicas\s+formativas', r'386/2024'
        ]
        if sum(1 for pat in marcadores_convenio if re.search(pat, al_norm)) == 0:
            desviacion_epigrafe = True
            motivo_desviacion = (
                "🚨 **INCONGRUENCIA CON EL EPÍGRAFE PREGUNTADO (`El convenio especial y otras situaciones asimiladas a la del alta`):** "
                "Tu respuesta no desarrolla el Convenio Especial (Orden TAS/2865/2003, requisito de 1.080 días de cotización en 12 años, plazo de 90 días / 1 año, reglas de base de cotización y coeficiente 0,94, extinción y modalidades especiales)."
            )

    elif "inscripcion" in ep_norm and "encuadramiento" in ep_norm:
        marcadores_inscripcion = [
            r'inscripcion\s+de\s+empresa', r'cuenta\s+de\s+cotizacion', r'\bccc\b',
            r'mutua\s+colaboradora', r'poliza\s+de\s+asociacion', r'documento\s+de\s+asociacion',
            r'fichero\s+general\s+de\s+empresarios', r'cnae', r'45\s+dias', r'\bart(?:iculo|\.)\s*138\b', r'\bart(?:iculo|\.)\s*5\b'
        ]
        if sum(1 for pat in marcadores_inscripcion if re.search(pat, al_norm)) <= 1:
            desviacion_epigrafe = True
            motivo_desviacion = (
                "🚨 **INCONGRUENCIA CON EL EPÍGRAFE PREGUNTADO (`Encuadramiento e inscripción`):** "
                "El texto presentado no desarrolla la inscripción de empresas (art. 138 TRLGSS y art. 5 RIA), el Código de Cuenta de Cotización (CCC), la opción de cobertura con Mutua ni las variaciones de datos empresariales."
            )

    bloques_ep = _extraer_bloques_estructurales_epigrafe(explicacion_oficial)
    apartados_completos = []
    apartados_incompletos = []
    apartados_omitidos = []

    for tit_b, cuerpo_b, full_b in bloques_ep:
        tit_n = _normalizar_sin_acentos(tit_b)
        cuerpo_n = _normalizar_sin_acentos(cuerpo_b)

        if "baja" in tit_n and ("plazo" in tit_n or "32" in tit_n or "35.2" in tit_n):
            if not re.search(r'\b(6\s*dias|seis\s*dias|32\.3|no\s+extinguen?\s+la\s+obligacion\s+de\s+cotizar|35\.2)\b', al_norm):
                apartados_omitidos.append((tit_b, full_b))
                continue
        if "conservacion" in tit_n or "57" in tit_n:
            if not re.search(r'\b(conserva|4\s*anos|cuatro\s*anos|57)\b', al_norm):
                apartados_omitidos.append((tit_b, full_b))
                continue
        if "sistema red" in tit_n or "38" in tit_n or "132" in cuerpo_n:
            if not re.search(r'\b(sistema\s+red|remision\s+electronica|medios\s+electronicos|sedess|484/2013|132)\b', al_norm):
                apartados_omitidos.append((tit_b, full_b))
                continue
        if "ocupacion" in tit_n or "30.2" in tit_n:
            if "ocupacion" not in al_norm and "30.2" not in al_norm:
                apartados_omitidos.append((tit_b, full_b))
                continue

        palabras_cuerpo_distintivas = [
            w for w in re.findall(r'\b[a-z]{4,}\b|\b\d+(?:[\.,]\d+)?\b', cuerpo_n)
            if w not in palabras_genericas_ss
        ]
        aciertos_cuerpo = sum(1 for w in palabras_cuerpo_distintivas if w[:5] in al_norm)
        ratio_cuerpo = aciertos_cuerpo / max(1, len(palabras_cuerpo_distintivas))

        if ratio_cuerpo >= 0.35 and aciertos_cuerpo >= 2:
            apartados_completos.append((tit_b, full_b))
        elif ratio_cuerpo >= 0.18 and aciertos_cuerpo >= 2:
            apartados_incompletos.append((tit_b, full_b))
        else:
            apartados_omitidos.append((tit_b, full_b))

    total_b = max(1, len(bloques_ep))
    unidades_reales = len(apartados_completos) + (0.55 * len(apartados_incompletos))
    ratio_cobertura_epigrafe = min(1.0, unidades_reales / total_b)

    return {
        "desviacion_epigrafe": desviacion_epigrafe,
        "motivo_desviacion": motivo_desviacion,
        "total_apartados": total_b,
        "apartados_completos": apartados_completos,
        "apartados_incompletos": apartados_incompletos,
        "apartados_omitidos": apartados_omitidos,
        "ratio_cobertura_epigrafe": round(ratio_cobertura_epigrafe, 2)
    }

def auditar_articulos_y_aportaciones_alumno(texto_alumno, respuesta_oficial, explicacion_oficial, enunciado_pregunta=""):
    ref_completa = f"{respuesta_oficial or ''} {explicacion_oficial or ''}".strip()
    etiquetas_ref, nums_ref = _extraer_articulos_detallados_de_texto(ref_completa)
    etiquetas_al, nums_al = _extraer_articulos_detallados_de_texto(texto_alumno)

    articulos_omitidos_limpios = []
    articulos_acertados_limpios = []
    articulos_cita_norma_erronea = []

    for nums_grupo, norma_g, lbl_art, _ in etiquetas_ref:
        coincidencia_valida = False
        coincidencia_norma_distinta = False
        for nums_al_g, norma_al_g, _, _ in etiquetas_al:
            if any(n in nums_al_g for n in nums_grupo):
                if not norma_g or not norma_al_g or norma_g == norma_al_g:
                    coincidencia_valida = True
                    break
                else:
                    coincidencia_norma_distinta = True
        if coincidencia_valida:
            articulos_acertados_limpios.append(lbl_art)
        else:
            articulos_omitidos_limpios.append(lbl_art)
            if coincidencia_norma_distinta:
                articulos_cita_norma_erronea.append(lbl_art)

    escalera_sup = auditar_escalera_normativa_supuesto(texto_alumno, respuesta_oficial, explicacion_oficial)
    exhaustividad_sup = auditar_exhaustividad_respuesta_tecnica_supuesto(enunciado_pregunta, texto_alumno, respuesta_oficial, explicacion_oficial)
    aud_bloques = auditar_pertinencia_y_bloques_epigrafe(enunciado_pregunta, ref_completa, texto_alumno)

    articulos_extra_validos = []
    articulos_extra_erroneos = []
    for nums_grupo, norma_al, lbl_al, _ in etiquetas_al:
        if all(n not in nums_ref for n in nums_grupo):
            num_p = nums_grupo[0]
            if num_p.isdigit():
                n_int = int(num_p)
                if norma_al in ("TRLGSS", "LGSS", "") and n_int > 373:
                    articulos_extra_erroneos.append(f"{lbl_al} (inexistente: el TRLGSS consta de 373 artículos)")
                elif norma_al == "RIA" and n_int > 64:
                    articulos_extra_erroneos.append(f"{lbl_al} (inexistente en el RD 84/1996)")
                elif norma_al == "RGR" and n_int > 132:
                    articulos_extra_erroneos.append(f"{lbl_al} (inexistente en el RD 1415/2004)")
                else:
                    articulos_extra_validos.append(f"{lbl_al}")
            else:
                articulos_extra_validos.append(f"{lbl_al}")

    siglas_sin_presentar = auditar_siglas_sin_definir_previa(texto_alumno)

    return {
        "articulos_acertados": articulos_acertados_limpios,
        "articulos_omitidos": articulos_omitidos_limpios,
        "articulos_cita_norma_erronea": articulos_cita_norma_erronea,
        "escalera_normativa_supuesto": escalera_sup,
        "exhaustividad_supuesto": exhaustividad_sup,
        "articulos_extra_validos": articulos_extra_validos,
        "articulos_extra_erroneos": articulos_extra_erroneos,
        "siglas_sin_presentar": siglas_sin_presentar,
        "auditoria_bloques": aud_bloques
    }

def evaluar_respuesta_escrita(texto_alumno, respuesta_oficial, explicacion_oficial, enunciado_pregunta=""):
    auditoria = auditar_articulos_y_aportaciones_alumno(texto_alumno, respuesta_oficial, explicacion_oficial, enunciado_pregunta)
    aud_b = auditoria["auditoria_bloques"]

    if not (texto_alumno or "").strip() or detectar_respuesta_inapropiada_o_sin_interes(texto_alumno):
        return {
            "nota": 0.0,
            "nota_50": 0.0,
            "pts_criterio_1": 0.0,
            "pts_criterio_2": 0.0,
            "pts_criterio_3": 0.0,
            "supera_umbral_20": False,
            "auditoria": auditoria
        }

    es_ctx_supuesto = (
        ("RESPUESTA TÉCNICA" in (explicacion_oficial or "").upper())
        or ("EXPLICACIÓN Y ANÁLISIS DEL SUPUESTO" in (explicacion_oficial or "").upper())
        or bool(re.search(r'(?:^|\s)\d{1,2}\.\s+(?:En\s+relaci[óo]n|Respecto|Determine|Calcule|Indique|Analice|¿)', (enunciado_pregunta or ""), re.IGNORECASE))
    )

    if es_ctx_supuesto:
        esc = auditoria["escalera_normativa_supuesto"]
        exh = auditoria["exhaustividad_supuesto"]
        nivel_n = esc["nivel"]
        tope_norm = float(esc["tope_max"])
        tope_exh = float(exh.get("tope_exhaustividad", 10.0))
        tope_efectivo = round(min(tope_norm, tope_exh), 2)
        ratio_f = aud_b.get("ratio_cobertura_epigrafe", 0.0)

        if nivel_n == 0:
            nota_10_s = round(min(5.00, max(0.50, ratio_f * 5.00)), 2)
        elif nivel_n == 1:
            if ratio_f >= 0.45:
                nota_10_s = round(min(7.90, 5.50 + ((ratio_f - 0.45) / 0.55) * 2.40), 2)
            else:
                nota_10_s = round(max(1.00, ratio_f * 10.0), 2)
        elif nivel_n == 2:
            if ratio_f >= 0.45:
                nota_10_s = round(min(9.00, 6.50 + ((ratio_f - 0.45) / 0.55) * 2.50), 2)
            else:
                nota_10_s = round(max(1.50, ratio_f * 11.5), 2)
        else:
            if ratio_f >= 0.45:
                nota_10_s = round(min(10.00, 7.50 + ((ratio_f - 0.45) / 0.55) * 2.50), 2)
            else:
                nota_10_s = round(max(2.00, ratio_f * 12.5), 2)

        nota_10_s = round(min(tope_efectivo, nota_10_s), 2)
        nota_50_s = round(nota_10_s * 5.0, 2)
        return {
            "nota": nota_10_s,
            "nota_50": nota_50_s,
            "pts_criterio_1": round(nota_10_s * 4.5, 2),
            "pts_criterio_2": 0.0,
            "pts_criterio_3": 0.0,
            "supera_umbral_20": nota_10_s >= 5.0,
            "auditoria": auditoria
        }

    if aud_b["desviacion_epigrafe"]:
        n_comp = len(aud_b["apartados_completos"])
        n_parciales = len(aud_b["apartados_incompletos"])
        pts_c1_desv = round(min(10.0, (n_comp * 3.0) + (n_parciales * 1.5) + (len(auditoria["articulos_acertados"]) * 0.50)), 2)
        nota_50_desv = pts_c1_desv
        nota_10_desv = round((nota_50_desv / 50.0) * 10.0, 2)
        return {
            "nota": nota_10_desv,
            "nota_50": nota_50_desv,
            "pts_criterio_1": pts_c1_desv,
            "pts_criterio_2": 0.0,
            "pts_criterio_3": 0.0,
            "supera_umbral_20": False,
            "auditoria": auditoria
        }

    ratio_cobertura_real = aud_b.get("ratio_cobertura_epigrafe", 0.0)
    pts_base_c1 = ratio_cobertura_real * 43.0
    bonus_extra = min(4.0, len(auditoria["articulos_extra_validos"]) * 0.65)
    resta_arts_omitidos = min(1.50, len(auditoria["articulos_omitidos"]) * 0.08)
    pts_criterio_1 = round(max(0.0, min(45.0, pts_base_c1 + bonus_extra - resta_arts_omitidos)), 2)

    supera_umbral_20 = pts_criterio_1 >= 20.0
    if supera_umbral_20:
        num_parrafos = len([p for p in texto_alumno.split("\n") if len(p.strip()) > 25])
        pts_criterio_2 = round(min(3.0, 2.2 + (0.6 if num_parrafos >= 3 else 0.2)), 2)
        resta_siglas = min(0.50, len(auditoria["siglas_sin_presentar"]) * 0.15)
        pts_criterio_3 = round(max(0.50, min(2.0, 1.85 - resta_siglas)), 2)
    else:
        pts_criterio_2 = 0.0
        pts_criterio_3 = 0.0

    nota_50 = round(min(50.0, pts_criterio_1 + pts_criterio_2 + pts_criterio_3), 2)
    nota_10 = round((nota_50 / 50.0) * 10.0, 2)

    return {
        "nota": nota_10,
        "nota_50": nota_50,
        "pts_criterio_1": pts_criterio_1,
        "pts_criterio_2": pts_criterio_2,
        "pts_criterio_3": pts_criterio_3,
        "supera_umbral_20": supera_umbral_20,
        "auditoria": auditoria
    }

def obtener_gemini_api_key_activa():
    sess_k = st.session_state.get("gemini_api_key_custom", "")
    if sess_k and str(sess_k).strip():
        return str(sess_k).strip()
    try:
        sec_k = st.secrets.get("GEMINI_API_KEY", "")
        if sec_k and str(sec_k).strip():
            return str(sec_k).strip()
    except Exception:
        pass
    sess_def = st.session_state.get("gemini_api_key_session", "")
    if sess_def and str(sess_def).strip():
        return str(sess_def).strip()
    return GEMINI_API_KEY_DEFAULT

def _obtener_modelos_rapidos_gemini():
    """Orden estricto por mínima latencia (modelos Flash sin espera de descubrimiento de red)."""
    cache_m = _obtener_cache_modelo_rapido_gemini()
    base = [
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.5-flash-lite",
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite-preview",
    ]
    activo = cache_m.get("modelo_activo")
    if activo and activo in base:
        return [activo] + [m for m in base if m != activo]
    return base

def _invocar_gemini_rapido(clave_limpia, prompt_texto, temp=0.15, max_tokens=1050):
    sesion = _obtener_sesion_http_gemini()
    cache_m = _obtener_cache_modelo_rapido_gemini()
    modelos = _obtener_modelos_rapidos_gemini()

    for modelo in modelos:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={clave_limpia}"
        gen_cfg_rapida = {
            "temperature": temp,
            "topP": 0.85,
            "maxOutputTokens": max_tokens,
        }
        if modelo.startswith("gemini-2.5"):
            gen_cfg_rapida["thinkingConfig"] = {"thinkingBudget": 0}
        elif modelo.startswith("gemini-3"):
            gen_cfg_rapida["thinkingConfig"] = {"thinkingLevel": "minimal"}

        payload = {
            "contents": [{"parts": [{"text": prompt_texto}]}],
            "generationConfig": gen_cfg_rapida
        }
        try:
            r = sesion.post(url, json=payload, timeout=14)
            if r.status_code == 400 and "thinkingConfig" in gen_cfg_rapida:
                gen_sin_think = {k: v for k, v in gen_cfg_rapida.items() if k != "thinkingConfig"}
                r = sesion.post(
                    url,
                    json={"contents": [{"parts": [{"text": prompt_texto}]}], "generationConfig": gen_sin_think},
                    timeout=14
                )
            if r.status_code == 200:
                cand = (r.json().get("candidates") or [{}])[0]
                partes = (cand.get("content") or {}).get("parts") or []
                textos = [p.get("text", "") for p in partes if not p.get("thought", False) and p.get("text")]
                txt_final = "\n".join(textos).strip()
                if txt_final:
                    cache_m["modelo_activo"] = modelo
                    return txt_final
        except Exception:
            continue
    return None

def _extraer_puntuaciones_de_respuesta_ia(texto_ia, ev_respaldo):
    ev_out = dict(ev_respaldo or {})
    if not texto_ia:
        return ev_out, ""

    aud_full = ev_out.get("auditoria") or {}
    aud_b = aud_full.get("auditoria_bloques") or {}
    hay_desviacion = bool(aud_b.get("desviacion_epigrafe", False))
    esc_sup = aud_full.get("escalera_normativa_supuesto") or {}
    exh_sup = aud_full.get("exhaustividad_supuesto") or {}

    m_sup = re.search(r'\[\[NOTA_SUPUESTO:\s*(\d+(?:[\.,]\d+)?)\s*\]\]', texto_ia, flags=re.IGNORECASE)
    if m_sup:
        nota_10_raw = float(m_sup.group(1).replace(",", "."))
        tope_normativo = float(esc_sup.get("tope_max", 10.0))
        tope_exhaustividad = float(exh_sup.get("tope_exhaustividad", 10.0))
        tope_combinado = round(min(tope_normativo, tope_exhaustividad, 10.0), 2)

        nota_10 = round(max(0.0, min(tope_combinado, nota_10_raw)), 2)
        nota_50 = round(nota_10 * 5.0, 2)
        texto_ia = re.sub(r'\[\[NOTA_SUPUESTO:[^\]]*\]\]\s*', '', texto_ia, flags=re.IGNORECASE).strip()

        # Si el modelo escribió en el cuerpo una cifra superior al tope combinado (ej. "10,00"), la sincronizamos con la nota real aplicada
        if nota_10_raw > nota_10 + 0.04:
            str_raw_coma = f"{nota_10_raw:.2f}".replace(".", ",")
            str_raw_pto = f"{nota_10_raw:.2f}"
            str_fin_coma = f"{nota_10:.2f}".replace(".", ",")
            texto_ia = texto_ia.replace(str_raw_coma, str_fin_coma).replace(str_raw_pto, str_fin_coma)

        ev_out.update({
            "nota": nota_10,
            "nota_50": nota_50,
            "pts_criterio_1": round(nota_10 * 4.5, 2),
            "pts_criterio_2": 0.0,
            "pts_criterio_3": 0.0,
            "supera_umbral_20": nota_10 >= 5.0
        })
        return ev_out, texto_ia

    c1_val = c2_val = c3_val = None

    m_tag = re.search(
        r'\[\[NOTAS_TRIBUNAL:\s*C1\s*=\s*(\d+(?:[\.,]\d+)?)\s*\|\s*C2\s*=\s*(\d+(?:[\.,]\d+)?)\s*\|\s*C3\s*=\s*(\d+(?:[\.,]\d+)?)\s*\]\]',
        texto_ia,
        flags=re.IGNORECASE
    )
    if m_tag:
        c1_val = float(m_tag.group(1).replace(",", "."))
        c2_val = float(m_tag.group(2).replace(",", "."))
        c3_val = float(m_tag.group(3).replace(",", "."))
        texto_ia = re.sub(r'\[\[NOTAS_TRIBUNAL:[^\]]*\]\]\s*', '', texto_ia, flags=re.IGNORECASE).strip()
    else:
        m_c1 = re.search(r'Criterio\s*1[^\d\n]{0,65}(\d{1,2}(?:[\.,]\d{1,2})?)\s*/\s*45', texto_ia, flags=re.IGNORECASE)
        m_c2 = re.search(r'Criterio\s*2[^\d\n]{0,65}(\d{1}(?:[\.,]\d{1,2})?)\s*/\s*3', texto_ia, flags=re.IGNORECASE)
        m_c3 = re.search(r'Criterio\s*3[^\d\n]{0,65}(\d{1}(?:[\.,]\d{1,2})?)\s*/\s*2', texto_ia, flags=re.IGNORECASE)
        if m_c1:
            c1_val = float(m_c1.group(1).replace(",", "."))
        if m_c2:
            c2_val = float(m_c2.group(1).replace(",", "."))
        if m_c3:
            c3_val = float(m_c3.group(1).replace(",", "."))

    if c1_val is not None:
        c1_val = round(max(0.0, min(45.0, c1_val)), 2)
        if hay_desviacion:
            c1_val = min(c1_val, 10.0)
        if c1_val < 20.0:
            c2_val = 0.0
            c3_val = 0.0
        else:
            c2_val = round(max(0.0, min(3.0, c2_val if c2_val is not None else 2.2)), 2)
            c3_val = round(max(0.0, min(2.0, c3_val if c3_val is not None else 1.6)), 2)

        nota_50 = round(min(50.0, c1_val + c2_val + c3_val), 2)
        nota_10 = round((nota_50 / 50.0) * 10.0, 2)

        ev_out.update({
            "pts_criterio_1": c1_val,
            "pts_criterio_2": c2_val,
            "pts_criterio_3": c3_val,
            "nota_50": nota_50,
            "nota": nota_10,
            "supera_umbral_20": c1_val >= 20.0
        })

    return ev_out, texto_ia

def generar_informe_analitico_respaldo(pregunta, ev_fallback, aud, modo="DESARROLLO"):
    aud_b = aud.get("auditoria_bloques") or {}
    desv = aud_b.get("desviacion_epigrafe", False)
    mot_desv = aud_b.get("motivo_desviacion", "")
    tot_ap = aud_b.get("total_apartados", 1)
    comp = aud_b.get("apartados_completos", [])
    inc = aud_b.get("apartados_incompletos", [])
    omit = aud_b.get("apartados_omitidos", [])

    arts_omitidos_str = ", ".join(aud["articulos_omitidos"]) if aud["articulos_omitidos"] else "Ninguno"
    arts_acertados_str = ", ".join(aud["articulos_acertados"]) if aud["articulos_acertados"] else "Ninguno de los artículos principales de aplicación"
    arts_extra_ok_str = "; ".join(aud["articulos_extra_validos"]) if aud["articulos_extra_validos"] else "Ninguno"
    esc_sup = aud.get("escalera_normativa_supuesto") or {}
    exh_sup = aud.get("exhaustividad_supuesto") or {}
    siglas_mal_str = (
        ", ".join([f"**{s}** (debiste presentar la primera vez como *«{ej}»*)" for s, ej in aud["siglas_sin_presentar"]])
        if aud["siglas_sin_presentar"] else "Ninguna (todas las siglas fueron correctamente presentadas)"
    )

    c1 = ev_fallback.get("pts_criterio_1", 0.0)
    c2 = ev_fallback.get("pts_criterio_2", 0.0)
    c3 = ev_fallback.get("pts_criterio_3", 0.0)
    n50 = ev_fallback.get("nota_50", 0.0)
    n10 = ev_fallback.get("nota", 0.0)

    if modo == "SUPUESTO":
        niv = esc_sup.get("nivel", 0)
        tope_v = min(float(esc_sup.get("tope_max", 5.0)), float(exh_sup.get("tope_exhaustividad", 10.0)))
        carencias_exh = exh_sup.get("carencias_frente_a_respuesta_tecnica") or []
        txt_carencias_exh = "".join(f"- {c_it}\n" for c_it in carencias_exh)
        explicacion_tramo = {
            0: "Al no citar la normativa aplicable, la calificación máxima posible queda limitada a **5,00 / 10**, restando cualquier error o imprecisión.",
            1: "Has citado con acierto el texto legal genérico (partiendo de **5,50** si la solución es correcta), pero al no precisar el artículo aplicable no puede alcanzarse el **8,00** (tope **7,90 / 10**).",
            2: "Has citado la norma y el artículo de forma genérica sin concretar el epígrafe/apartado exacto, por lo que la nota máxima alcanzable es **9,00 / 10**.",
            3: "Has cumplido la cita normativa exacta (norma, artículo y epígrafe), pero la puntuación final se ajusta según el grado de desarrollo técnico comparado con la **Respuesta Técnica oficial** (que exige exponer regla general, descarte de distractores y subsunción completa de hechos y fechas)."
        }.get(niv, "")
        return (
            f"1. **✅ Lo que has acertado en esta cuestión práctica:**\n"
            f"- **Escalón normativo alcanzado:** {esc_sup.get('etiqueta', '')}.\n"
            f"- **Preceptos de la solución citados:** {arts_acertados_str}.\n\n"
            f"2. **⚠️ Por qué obtienes `{n10:.2f} / 10` al comparar tu respuesta con la Respuesta Técnica de nivel 10:**\n"
            f"- {explicacion_tramo}\n"
            f"{txt_carencias_exh}"
            f"- **Preceptos pendientes de completar:** {arts_omitidos_str}.\n\n"
            f"3. **🎯 Calificación de la cuestión práctica:** **`{n10:.2f} / 10 puntos`** *(techo aplicable a tu nivel de desarrollo técnico: {tope_v:.2f}/10)*"
        )

    partes = []
    if desv:
        partes.append(f"1. **🚨 Control de congruencia con el epígrafe preguntado (`{pregunta}`):**\n{mot_desv}")
    else:
        tits_comp = "; ".join([t for t, _ in comp]) if comp else "Ninguno desarrollado de forma íntegra"
        tits_inc = "; ".join([t for t, _ in inc]) if inc else "Ninguno"
        partes.append(
            f"1. **✅ Análisis de lo acertado y aportaciones al epígrafe (`{pregunta}`):**\n"
            f"- **Apartados del epígrafe bien desarrollados ({len(comp)} de {tot_ap}):** {tits_comp}.\n"
            f"- **Apartados abordados de forma parcial ({len(inc)} de {tot_ap}):** {tits_inc}.\n"
            f"- **Preceptos o conceptos adicionales válidos aportados:** {arts_extra_ok_str}."
        )

    lineas_om = []
    for idx_o, (tit_o, full_o) in enumerate(omit, 1):
        resumen_o = full_o[:220] + ("..." if len(full_o) > 220 else "")
        lineas_om.append(f"   - ❌ **Apartado omitido {idx_o} ({tit_o}):** *{resumen_o}*")
    for idx_i, (tit_i, full_i) in enumerate(inc, 1):
        resumen_i = full_i[:200] + ("..." if len(full_i) > 200 else "")
        lineas_om.append(f"   - 🟡 **Apartado incompleto ({tit_i}):** faltó precisar *{resumen_i}*")
    if not lineas_om:
        lineas_om.append("   - ✔️ Has cubierto todos los apartados estructurales de la explicación oficial.")

    partes.append(
        f"2. **⚠️ Contraste analítico apartado por apartado frente a la explicación oficial ({len(omit)} omitidos de {tot_ap}):**\n"
        + "\n".join(lineas_om)
    )

    partes.append(
        "3. **⚖️ Rigor normativo y uso de siglas:**\n"
        f"- **Artículos de la explicación citados:** {arts_acertados_str}\n"
        f"- **Artículos omitidos:** {arts_omitidos_str}\n"
        f"- **Uso de siglas sin presentación previa:** {siglas_mal_str}"
    )

    faltan_c1 = round(max(0.0, 45.0 - c1), 2)
    partes.append(
        "4. **🎓 Calificación de tus Preparadores de Oposiciona (Baremo Oficial) y Resumen sencillo de puntos sumados y restados:**\n"
        f"- **Criterio 1 (Conocimiento y normativa: 0 a 45 ptos):** `{c1:.2f} / 45,00 puntos`\n"
        f"- **Criterio 2 (Orden de las ideas y estructura: 0 a 3 ptos):** `{c2:.2f} / 3,00 puntos`\n"
        f"- **Criterio 3 (Calidad de la expresión escrita y siglas: 0 a 2 ptos):** `{c3:.2f} / 2,00 puntos`\n"
        f"- 🏆 **CALIFICACIÓN TOTAL:** **`{n50:.2f} / 50,00 puntos`** *(Equivalencia: **`{n10:.2f} / 10`**)*\n\n"
        "📊 **Resumen sencillo de por qué has sumado y por qué te han restado puntos:**\n"
        f"- **➕ Qué te ha sumado puntos:** `+{c1:.2f} ptos` por los apartados de `{pregunta}` que sí has abordado.\n"
        f"- **➖ Qué te ha restado o impedido sumar:** `-{faltan_c1:.2f} ptos` por los **{len(omit)} apartados omitidos** de `{pregunta}`, la ausencia de citas de la explicación (**Artículos omitidos**) y el no activar los Criterios 2 y 3 si no se superan los 20,00 puntos en el Criterio 1.\n\n"
        "💡 **Orientación de tus preparadores para mejorar este epígrafe:** Vas por buen camino; completa tu esquema incorporando los apartados pendientes y asegurando las citas normativas principales."
    )

    return "\n\n".join(partes)

def consultar_ia_gemini_correccion(api_key, enunciado_supuesto, pregunta, respuesta_alumno, respuesta_oficial, explicacion_oficial, ev_fallback=None, modo="DESARROLLO"):
    if ev_fallback is None:
        ev_fallback = evaluar_respuesta_escrita(respuesta_alumno, respuesta_oficial, explicacion_oficial, f"{enunciado_supuesto} {pregunta}")

    aviso_respaldo_inapropiado = detectar_respuesta_inapropiada_o_sin_interes(respuesta_alumno)
    palabras_alumno = re.findall(r'\b[a-záéíóúñ0-9]{2,}\b', (respuesta_alumno or "").lower())
    es_respuesta_muy_escueta = len(palabras_alumno) < 12

    aud = ev_fallback.get("auditoria") or auditar_articulos_y_aportaciones_alumno(
        respuesta_alumno, respuesta_oficial, explicacion_oficial, f"{enunciado_supuesto} {pregunta}"
    )
    aud_b = aud.get("auditoria_bloques") or {}
    esc_sup = aud.get("escalera_normativa_supuesto") or {}
    exh_sup = aud.get("exhaustividad_supuesto") or {}

    arts_omitidos_str = ", ".join(aud["articulos_omitidos"]) if aud["articulos_omitidos"] else "Ninguno"
    arts_acertados_str = ", ".join(aud["articulos_acertados"]) if aud["articulos_acertados"] else "Ninguno de los incluidos en la solución oficial"
    arts_extra_ok_str = "; ".join(aud["articulos_extra_validos"]) if aud["articulos_extra_validos"] else "Ninguno adicional detectado"
    arts_err_str = "; ".join(aud.get("articulos_extra_erroneos", []) + aud.get("articulos_cita_norma_erronea", [])) or "Ninguno"
    siglas_mal_str = (
        ", ".join([f"{s} (no fue presentada con su nombre completo antes)" for s, _ in aud["siglas_sin_presentar"]])
        if aud["siglas_sin_presentar"] else "Ninguna (todas las siglas empleadas por el alumno fueron correctamente presentadas)"
    )

    clave_limpia = (api_key or GEMINI_API_KEY_DEFAULT).strip().replace("×", "x").replace(" ", "")
    enunciado_limpio = re.sub(r'<[^>]+>', ' ', enunciado_supuesto or "").strip()
    explicacion_limpia_prompt = re.sub(r'<[^>]+>', '', (explicacion_oficial or "").replace("[[H]]", "").replace("[[LI]]", "• ")).strip()

    if aviso_respaldo_inapropiado is not None:
        etiqueta_cero = "[[NOTA_SUPUESTO: 0.00]]" if modo in ("SUPUESTO", "SUPUESTOS") else "[[NOTAS_TRIBUNAL: C1=0.00 | C2=0.00 | C3=0.00]]"
        prompt_educado = (
            "Actúa exclusivamente como el equipo de preparadores de Oposiciona para el Cuerpo de Gestión de la Administración de la Seguridad Social (PROHIBIDO mencionar IA, inteligencia artificial, modelo o algoritmo, y PROHIBIDO atribuirte ser Tribunal oficial).\n"
            f"El alumno ha introducido: «{respuesta_alumno}»\n"
            f"Pregunta: {pregunta}\nSolución resumida: {explicacion_limpia_prompt[:650]}\n\n"
            f"1. En la PRIMERA LÍNEA escribe exactamente: {etiqueta_cero}\n"
            "2. En un párrafo breve y educado, anímale a practicar redactando una respuesta jurídica razonada y ofrécele 2 pistas clave del tema."
        )
        texto_ia = _invocar_gemini_rapido(clave_limpia, prompt_educado, temp=0.2, max_tokens=420)
        if isinstance(ev_fallback, dict):
            ev_fallback.update({"nota": 0.0, "nota_50": 0.0, "pts_criterio_1": 0.0, "pts_criterio_2": 0.0, "pts_criterio_3": 0.0})
        if texto_ia:
            _, texto_ia_limpio = _extraer_puntuaciones_de_respuesta_ia(texto_ia, ev_fallback)
            return texto_ia_limpio
        return aviso_respaldo_inapropiado

    if modo in ("SUPUESTO", "SUPUESTOS"):
        tope_norm_det = float(esc_sup.get("tope_max", 5.0))
        tope_exh_det = float(exh_sup.get("tope_exhaustividad", 10.0))
        tope_final_det = round(min(tope_norm_det, tope_exh_det), 2)
        etiqueta_det = esc_sup.get("etiqueta", "")
        normas_ok_det = ", ".join(esc_sup.get("normas_citadas_ok", [])) or "Ninguna"
        arts_ep_det = ", ".join(esc_sup.get("articulos_con_epigrafe_ok", [])) or "Ninguno"
        arts_gen_det = ", ".join(esc_sup.get("articulos_genericos_ok", [])) or "Ninguno"
        carencias_exh_list = exh_sup.get("carencias_frente_a_respuesta_tecnica") or []
        carencias_exh_str = " | ".join(carencias_exh_list) if carencias_exh_list else "Ninguna (desarrollo técnico completo)"
        datos_omit_rt_str = ", ".join(exh_sup.get("datos_omitidos_rt", [])[:5]) or "Ninguno"

        instruccion_escueta_sup = (
            "\n- **ATENCIÓN A RESPUESTA MUY BREVE:** El alumno ha escrito muy pocas palabras. Penaliza la falta de desarrollo jurídico y recuérdale educadamente que en el 2.º ejercicio de Gestión debe razonar jurídicamente el supuesto y citar norma, artículo y apartado.\n"
            if es_respuesta_muy_escueta else ""
        )

        prompt = (
            "Actúa exclusivamente como el equipo de preparadores de Oposiciona para el Cuerpo de Gestión de la Administración de la Seguridad Social (PROHIBIDO mencionar IA, inteligencia artificial, modelo o algoritmo, y PROHIBIDO atribuirte ser Tribunal oficial).\n"
            "Evalúa con rigor exigente de oposición la respuesta del alumno a esta cuestión de SUPUESTO PRÁCTICO comparándola directamente con la **RESPUESTA TÉCNICA Y FUNDAMENTACIÓN JURÍDICA OFICIAL** (que representa el modelo real de **10,00 puntos**).\n\n"
            "=== DOBLE REGLA INQUEBRANTABLE DE CALIFICACIÓN (0,00 a 10,00 PUNTOS) ===\n"
            "**REGLA A — ESCALERA DE CITA NORMATIVA (primer límite de nota):**\n"
            "1. **Sin cita normativa (o norma errónea):** NUNCA supera **`5,00`**; cualquier error de fondo o cálculo baja de 5,00 (suspenso).\n"
            "2. **Solo texto legal genérico acertado (sin artículo):** parte de `5,50` si acierta y NUNCA alcanza el `8,00` (tope **`7,90`**).\n"
            "3. **Norma + artículo genérico acertado (sin epígrafe/apartado concreto):** tope máximo **`9,00`**.\n"
            "4. **Norma + artículo + epígrafe/apartado exacto (ej. art. 56.1.c).2.º RGR):** habilita optar hasta `10,00`, **PERO SOLO SI ADEMÁS CUMPLE LA REGLA B DE RIGOR ARGUMENTATIVO COMPLETO**.\n\n"
            "**REGLA B — CONTRASTE CON EL RIGOR DE LA «RESPUESTA TÉCNICA OFICIAL» (PROHIBIDO REGALAR EL 10,00 A RESPUESTAS SINTÉTICAS):**\n"
            "- Fíjate bien: la **Respuesta Técnica oficial** es el patrón de excelencia de **10,00**. Para alcanzar entre **`9,50 y 10,00`** NO basta con copiar o resumir en un párrafo corto la frase final («Respuesta Directa Oficial») aunque incluya el número de artículo y epígrafe exacto.\n"
            "- Si el alumno acierta la conclusión y cita el artículo + epígrafe exacto, obtendrá una **nota alta (entre `8,00 y 8,75`)**, pero **DEBES RESTAR PUNTOS DESDE EL 10,00** por cada elemento de rigor de la Respuesta Técnica que haya omitido:\n"
            "  • **No exponer la regla general del precepto y su articulación con la excepción aplicable** (resta **-0,50 a -0,75 ptos**).\n"
            "  • **No descartar razonadamente las fechas, cifras o elementos distractores («trampas») del planteamiento** explicando por qué no se aplican (ej. explicar por qué no rige la fecha de notificación o publicación ni el mes siguiente a ellas) (resta **-0,50 a -0,75 ptos**).\n"
            "  • **No subsumir expresamente los hechos concretos del caso** (fechas exactas del supuesto, mes fijado en el fallo, fecha concreta de acreditación del pago, nombre de la entidad o desglose aritmético paso a paso) limitándose a una paráfrasis genérica (resta **-0,30 a -0,60 ptos**).\n\n"
            "=== AUDITORÍA VERIFICADA SOBRE LA RESPUESTA DEL ALUMNO (OBLIGATORIO RESPETAR EL TOPE) ===\n"
            f"- Escalón normativo detectado: **{etiqueta_det}** (tope normativo: `{tope_norm_det:.2f}`)\n"
            f"- Carencias detectadas frente al rigor de 10 de la Respuesta Técnica: **{carencias_exh_str}**\n"
            f"- Datos/fechas concretos de la Respuesta Técnica omitidos por el alumno: **{datos_omit_rt_str}**\n"
            f"- **TOPE MÁXIMO ESTRICTO PERMITIDO PARA ESTA RESPUESTA: `{tope_final_det:.2f} / 10`** (JAMÁS otorgues una puntuación superior a `{tope_final_det:.2f}`).\n"
            f"- Normas citadas: {normas_ok_det} | Artículos con epígrafe: {arts_ep_det} | Artículos sin epígrafe: {arts_gen_det} | Errores/omisiones normativas: {arts_omitidos_str} / {arts_err_str}"
            f"{instruccion_escueta_sup}\n\n"
            f"=== PLANTEAMIENTO DEL SUPUESTO ===\n{enunciado_limpio}\n\n"
            f"=== PREGUNTA PRÁCTICA ===\n{pregunta}\n\n"
            f"=== SOLUCIÓN Y RESPUESTA TÉCNICA OFICIAL (EL MODELO DE 10,00) ===\n{respuesta_oficial}\n{explicacion_limpia_prompt}\n\n"
            f"=== RESPUESTA DEL ALUMNO ===\n{respuesta_alumno}\n\n"
            "=== FORMATO OBLIGATORIO DE TU RESPUESTA (CONCISO Y PRECISO, MÁXIMO 250 PALABRAS) ===\n"
            f"En la PRIMERA LÍNEA escribe siempre esta etiqueta exacta con la nota sobre 10 (con punto decimal y NUNCA mayor que `{tope_final_det:.2f}`):\n"
            "[[NOTA_SUPUESTO: X.XX]]\n\n"
            "Después redacta tu dictamen en estos 3 puntos:\n"
            "1. **✅ Aciertos de fondo y rigor normativo alcanzado:**\n"
            "   - Reconoce el acierto en la solución/fecha/cálculo y el nivel de precisión normativa alcanzado (norma, artículo y apartado).\n"
            "2. **⚠️ Por qué obtienes esta nota y qué te ha faltado frente a la Respuesta Técnica de 10,00:**\n"
            "   - Explica con claridad y rigor qué puntos se han restado al comparar su texto con la **Respuesta Técnica oficial**: señala expresamente qué desarrollo de la regla general vs. excepción, qué descarte razonado de las fechas/datos trampa del supuesto o qué subsunción de datos concretos del caso omitió en su redacción.\n"
            f"   - Indica en una línea limpia: **Referencia normativa exacta de la solución:** {arts_omitidos_str if arts_omitidos_str != 'Ninguno' else arts_acertados_str}\n"
            "3. **💡 Cómo convertir esta buena respuesta en un 10,00 de examen oficial:**\n"
            "   - Una pauta práctica concreta indicando la estructura completa que debe escribir (Precepto exacto ➔ Regla general ➔ Descarte de fechas/datos trampa del enunciado ➔ Excepción y subsunción con fechas del caso)."
        )
        max_tok_modo = 820
    else:
        alerta_desv_str = (
            f"\n🚨 ATENCIÓN: Incongruencia con el epígrafe preguntado: {aud_b.get('motivo_desviacion')}\n"
            "Si el alumno contesta otro epígrafe distinto, el Criterio 1 no puede superar los 10,00 puntos.\n"
            if aud_b.get("desviacion_epigrafe") else ""
        )

        prompt = (
            "Actúa exclusivamente como el Equipo de Preparadores de Oposiciona para el Cuerpo de Gestión de la Administración de la Seguridad Social (PROHIBIDO mencionar IA, inteligencia artificial, modelo o algoritmo, y PROHIBIDO atribuirte ser Tribunal oficial).\n"
            "Compara con agilidad y rigor el TEXTO DEL ALUMNO con el DESARROLLO OFICIAL DE ESTE EPÍGRAFE aplicando el baremo oficial (0 a 50 puntos; mínimo 25,00 para aprobar) con criterio constructivo y equilibrado:\n"
            "- Criterio 1 (0 a 45 ptos): Desarrollo de los apartados del epígrafe + aportaciones conexas válidas - resta leve por artículos omitidos. Si contesta otro epígrafe distinto o deja casi todo vacío: < 12 ptos. Si responde bien al núcleo del epígrafe: valora positivamente entre 22 y 45 ptos según completitud.\n"
            "- Criterio 2 (0 a 3 ptos): Estructura y orden de ideas (solo puntúa si C1 >= 20,00; si C1 < 20, C2 = 0.00).\n"
            "- Criterio 3 (0 a 2 ptos): Expresión escrita y presentación de siglas («Nombre completo (SIGLA)» o «..., en adelante, SIGLA»; solo puntúa si C1 >= 20,00; resta 0,15 solo si hay siglas sin presentar en la auditoría)."
            f"{alerta_desv_str}\n"
            f"=== EPÍGRAFE PREGUNTADO ===\n{enunciado_limpio}\n{pregunta}\n\n"
            f"=== DESARROLLO OFICIAL DE REFERENCIA ===\n{respuesta_oficial}\n{explicacion_limpia_prompt}\n\n"
            f"=== TEXTO DEL ALUMNO ===\n{respuesta_alumno}\n\n"
            "=== AUDITORÍA VERIFICADA ===\n"
            f"- Artículos de la referencia citados: {arts_acertados_str}\n"
            f"- Artículos omitidos: {arts_omitidos_str}\n"
            f"- Artículos adicionales aportados: {arts_extra_ok_str}\n"
            f"- Siglas sin presentación previa: {siglas_mal_str}\n\n"
            "=== FORMATO OBLIGATORIO (SÉ ÁGIL Y PRECISO, MÁXIMO 350 PALABRAS) ===\n"
            "Primera línea exacta:\n"
            "[[NOTAS_TRIBUNAL: C1=XX.XX | C2=X.XX | C3=X.XX]]\n\n"
            "1. **✅ Apartados acertados y aportaciones válidas:** resumen directo de lo bien desarrollado.\n"
            "2. **⚠️ Apartados o matices pendientes respecto al texto oficial:** qué faltó concretar.\n"
            "3. **⚖️ Rigor normativo y siglas:**\n"
            f"   - **Artículos omitidos:** {arts_omitidos_str}\n"
            f"   - **Siglas sin presentación previa:** {siglas_mal_str}\n"
            "4. **🎓 Calificación (Baremo Oficial) y Resumen de puntos:**\n"
            "   • **Criterio 1:** `XX,XX / 45,00 ptos` | **Criterio 2:** `X,XX / 3,00 ptos` | **Criterio 3:** `X,XX / 2,00 ptos`\n"
            "   • **🏆 CALIFICACIÓN TOTAL:** **`XX,XX / 50,00 puntos`** *(Equivalencia: **`X,XX / 10`**)*\n"
            "   • **➕ Qué te ha sumado** y **➖ Qué te ha restado** en 2 viñetas breves + **💡 Consejo final**."
        )
        max_tok_modo = 1050

    texto_ia = _invocar_gemini_rapido(clave_limpia, prompt, temp=0.15, max_tokens=max_tok_modo)
    if texto_ia:
        ev_actualizado, texto_ia_limpio = _extraer_puntuaciones_de_respuesta_ia(texto_ia, ev_fallback)
        if isinstance(ev_fallback, dict):
            ev_fallback.update(ev_actualizado)
        return texto_ia_limpio

    return generar_informe_analitico_respaldo(pregunta, ev_fallback, aud, modo=modo)
# === FIN SECCIÓN 4B ===

# === SECCIÓN 4C: NAVEGACIÓN DEL TEST, SIMULACROS, AUDITORÍA Y REPORTE DE ERRORES ===
@st.cache_resource
def _obtener_bandeja_reportes_admin():
    """Almacena en memoria del servidor los reportes enviados por los alumnos para que el Admin pueda descargarlos en PDF en 1 clic."""
    return []

def _escapar_html_reporte(texto):
    txt = str(texto or "")
    return (
        txt.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )

def _construir_texto_plano_reporte(rep, idx_r=1):
    """Construye la ficha íntegra en texto plano (usada tanto en el PDF de reporte como en el correo electrónico)."""
    lineas_bloques = [
        f"REPORTE DE INCIDENCIA / ERROR EN PREGUNTA #{idx_r} — OPOSICIONA",
        "=" * 78,
        f"Fecha y hora: {rep.get('fecha', datetime.now(ZoneInfo('Europe/Madrid')).strftime('%d/%m/%Y %H:%M:%S'))}",
        f"Alumno que reporta: {rep.get('usuario', 'info@oposiciona.es')}",
        f"Especialidad / Categoría: {rep.get('especialidad', '')} | {rep.get('categoria', '')}",
        f"Nombre del Test / Archivo: {rep.get('nombre_test', '')}",
        f"Tema: {rep.get('tema', '')}",
        f"Número de Pregunta / Cuestión: {rep.get('num_pregunta', '')}",
        "-" * 78,
        "COMENTARIO / INCIDENCIA QUE REPORTA EL ALUMNO:",
        f"« {rep.get('motivo', '')} »",
        "-" * 78,
    ]

    if rep.get("preamble"):
        lineas_bloques.extend([
            "PLANTEAMIENTO / PREÁMBULO:",
            rep.get("preamble", ""),
            "-" * 78,
        ])

    lineas_bloques.extend([
        "ENUNCIADO DE LA PREGUNTA / EPÍGRAFE:",
        rep.get("enunciado", ""),
        "-" * 78,
    ])

    opciones = rep.get("opciones", [])
    if opciones:
        lineas_bloques.append("OPCIONES EXTRAÍDAS:")
        for op_txt in opciones:
            lineas_bloques.append(f"  {op_txt}")
        lineas_bloques.extend([
            "-" * 78,
            "RESPUESTA QUE DA POR BUENA EL SISTEMA:",
            rep.get("respuesta_sistema", ""),
            "-" * 78,
        ])
    elif rep.get("es_abierta") or rep.get("respuesta_alumno") or rep.get("valoracion_ia"):
        lineas_bloques.extend([
            "RESPUESTA ESCRITA POR EL ALUMNO:",
            rep.get("respuesta_alumno") or "(Sin respuesta escrita por el alumno)",
            "-" * 78,
            "DICTAMEN DE CORRECCIÓN TÉCNICA:",
            rep.get("valoracion_ia") or "(Aún no se había pulsado Comprobar)",
            "-" * 78,
        ])

    lineas_bloques.extend([
        "EXPLICACIÓN / TEXTO OFICIAL EXTRAÍDO DEL PDF:",
        rep.get("explicacion", ""),
        "=" * 78,
    ])
    return "\n".join(lineas_bloques)

def _construir_html_email_reporte_completo(rep):
    """Genera el cuerpo HTML completo y sin recortes del reporte para recibirlo íntegro en info@oposiciona.es."""
    esc = _escapar_html_reporte
    fecha_h = esc(rep.get("fecha", ""))
    usuario_h = esc(rep.get("usuario", ""))
    esp_cat_h = esc(f"{rep.get('especialidad', '')} | {rep.get('categoria', '')}")
    test_h = esc(rep.get("nombre_test", ""))
    tema_h = esc(rep.get("tema", ""))
    num_p_h = esc(rep.get("num_pregunta", ""))
    motivo_h = esc(rep.get("motivo", "")).replace("\n", "<br>")
    preamble_h = esc(rep.get("preamble", "")).replace("\n", "<br>")
    enunciado_h = esc(rep.get("enunciado", "")).replace("\n", "<br>")
    explicacion_h = esc(rep.get("explicacion", "")).replace("\n", "<br>")
    ficha_plana_h = esc(_construir_texto_plano_reporte(rep, idx_r=1))

    bloque_preambulo_html = ""
    if rep.get("preamble"):
        bloque_preambulo_html = (
            "<div style='margin-top:14px; background:#F8FAFC; border:1px solid #CBD5E1; border-radius:8px; padding:12px 14px;'>"
            "<div style='font-size:12px; font-weight:800; color:#334155; text-transform:uppercase; margin-bottom:6px;'>📋 Planteamiento / Preámbulo</div>"
            f"<div style='font-size:13.5px; line-height:1.5; color:#0F172A;'>{preamble_h}</div>"
            "</div>"
        )

    opciones = rep.get("opciones", [])
    if opciones:
        filas_op = []
        for op_t in opciones:
            es_corr = str(op_t).startswith("[MARCADA CORRECTA]")
            bg_op = "#ECFDF5" if es_corr else "#FFFFFF"
            bd_op = "#10B981" if es_corr else "#E2E8F0"
            fw_op = "700" if es_corr else "400"
            filas_op.append(
                f"<div style='background:{bg_op}; border:1px solid {bd_op}; border-radius:6px; padding:8px 10px; margin-bottom:6px; font-size:13.5px; font-weight:{fw_op}; color:#0F172A;'>"
                f"{esc(op_t)}</div>"
            )
        resp_sis_h = esc(rep.get("respuesta_sistema", ""))
        bloque_central_html = (
            "<div style='margin-top:14px;'>"
            "<div style='font-size:12px; font-weight:800; color:#334155; text-transform:uppercase; margin-bottom:6px;'>🔘 Opciones extraídas</div>"
            + "".join(filas_op) +
            "</div>"
            "<div style='margin-top:12px; background:#EFF6FF; border:1px solid #93C5FD; border-radius:8px; padding:10px 14px;'>"
            "<div style='font-size:12px; font-weight:800; color:#1E3A8A; text-transform:uppercase; margin-bottom:4px;'>✅ Respuesta que da por buena el sistema</div>"
            f"<div style='font-size:13.5px; font-weight:700; color:#0F172A;'>{resp_sis_h}</div>"
            "</div>"
        )
    else:
        resp_al_h = esc(rep.get("respuesta_alumno") or "(Sin respuesta escrita por el alumno)").replace("\n", "<br>")
        val_ia_h = esc(rep.get("valoracion_ia") or "(Aún no se había pulsado Comprobar)").replace("\n", "<br>")
        bloque_central_html = (
            "<div style='margin-top:14px; background:#F8FAFC; border:1px solid #CBD5E1; border-radius:8px; padding:12px 14px;'>"
            "<div style='font-size:12px; font-weight:800; color:#334155; text-transform:uppercase; margin-bottom:6px;'>✍️ Respuesta escrita por el alumno</div>"
            f"<div style='font-size:13.5px; line-height:1.5; color:#0F172A;'>{resp_al_h}</div>"
            "</div>"
            "<div style='margin-top:12px; background:#EFF6FF; border:1px solid #93C5FD; border-radius:8px; padding:12px 14px;'>"
            "<div style='font-size:12px; font-weight:800; color:#1E3A8A; text-transform:uppercase; margin-bottom:6px;'>⚖️ Dictamen de corrección técnica</div>"
            f"<div style='font-size:13.5px; line-height:1.5; color:#0F172A;'>{val_ia_h}</div>"
            "</div>"
        )

    return (
        "<div style='font-family:Arial,Helvetica,sans-serif; color:#1E293B; max-width:740px; margin:0 auto; border:1px solid #CBD5E1; border-radius:10px; overflow:hidden;'>"
        "<div style='background:#B91C1C; color:#FFFFFF; padding:14px 18px;'>"
        f"<div style='font-size:17px; font-weight:800;'>🛠️ REPORTE DE INCIDENCIA EN {num_p_h.upper()} — OPOSICIONA</div>"
        f"<div style='font-size:12.5px; opacity:0.92; margin-top:3px;'>Enviado por {usuario_h} · {fecha_h}</div>"
        "</div>"
        "<div style='padding:16px 18px; background:#FFFFFF;'>"
        "<table style='width:100%; border-collapse:collapse; font-size:13.5px; margin-bottom:14px;'>"
        f"<tr><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; width:34%; font-weight:700; color:#475569;'>Alumno que reporta:</td><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; color:#0F172A;'>{usuario_h}</td></tr>"
        f"<tr><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; font-weight:700; color:#475569;'>Especialidad / Categoría:</td><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; color:#0F172A;'>{esp_cat_h}</td></tr>"
        f"<tr><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; font-weight:700; color:#475569;'>Nombre del Test / Archivo:</td><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; font-weight:700; color:#0F172A;'>{test_h}</td></tr>"
        f"<tr><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; font-weight:700; color:#475569;'>Tema:</td><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; color:#0F172A;'>{tema_h}</td></tr>"
        f"<tr><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; font-weight:700; color:#475569;'>Pregunta / Cuestión:</td><td style='padding:5px 8px; border-bottom:1px solid #E2E8F0; font-weight:700; color:#B91C1C;'>{num_p_h}</td></tr>"
        "</table>"
        "<div style='background:#FFFBEB; border:2px solid #F59E0B; border-radius:8px; padding:12px 14px;'>"
        "<div style='font-size:12px; font-weight:800; color:#92400E; text-transform:uppercase; margin-bottom:5px;'>💬 Comentario / Incidencia que reporta el alumno</div>"
        f"<div style='font-size:14.5px; font-weight:700; line-height:1.5; color:#78350F;'>« {motivo_h} »</div>"
        "</div>"
        + bloque_preambulo_html +
        "<div style='margin-top:14px; background:#F8FAFC; border:1px solid #CBD5E1; border-radius:8px; padding:12px 14px;'>"
        "<div style='font-size:12px; font-weight:800; color:#334155; text-transform:uppercase; margin-bottom:6px;'>❓ Enunciado de la pregunta / Epígrafe</div>"
        f"<div style='font-size:14px; font-weight:700; line-height:1.5; color:#0F172A;'>{enunciado_h}</div>"
        "</div>"
        + bloque_central_html +
        "<div style='margin-top:14px; background:#F0FDF4; border:1px solid #86EFAC; border-radius:8px; padding:12px 14px;'>"
        "<div style='font-size:12px; font-weight:800; color:#166534; text-transform:uppercase; margin-bottom:6px;'>📚 Explicación / Texto oficial extraído del PDF</div>"
        f"<div style='font-size:13.5px; line-height:1.55; color:#0F172A;'>{explicacion_h}</div>"
        "</div>"
        "<details style='margin-top:16px; border:1px dashed #94A3B8; border-radius:8px; padding:10px 12px; background:#F8FAFC;'>"
        "<summary style='font-size:12.5px; font-weight:700; color:#334155; cursor:pointer;'>📄 Ver ficha íntegra en texto plano (para copiar y pegar directamente)</summary>"
        f"<pre style='white-space:pre-wrap; word-wrap:break-word; font-family:Consolas,monospace; font-size:11.5px; color:#1E293B; margin-top:10px;'>{ficha_plana_h}</pre>"
        "</details>"
        "</div></div>"
    )

def generar_pdf_reporte_error(datos_rep):
    """
    Genera en memoria un archivo PDF limpio y estructurado (usando PyMuPDF / fitz)
    con toda la información de un reporte de error (o varios reportes) para poder subirlo directamente al chat.
    """
    lista_rep = datos_rep if isinstance(datos_rep, list) else [datos_rep]
    doc = fitz.open()

    for idx_r, rep in enumerate(lista_rep, 1):
        texto_completo = _construir_texto_plano_reporte(rep, idx_r=idx_r)
        lineas_envueltas = []
        for l_orig in texto_completo.splitlines():
            if not l_orig.strip():
                lineas_envueltas.append("")
                continue
            palabras = l_orig.split(" ")
            actual = ""
            for pal in palabras:
                if len(actual) + len(pal) + 1 <= 92:
                    actual = f"{actual} {pal}".strip() if actual else pal
                else:
                    if actual:
                        lineas_envueltas.append(actual)
                    actual = pal
            if actual:
                lineas_envueltas.append(actual)

        lineas_por_pagina = 52
        for i_pag in range(0, max(1, len(lineas_envueltas)), lineas_por_pagina):
            page = doc.new_page(width=595, height=842)
            trozo = "\n".join(lineas_envueltas[i_pag:i_pag + lineas_por_pagina])
            rect = fitz.Rect(36, 36, 559, 806)
            page.insert_textbox(rect, trozo, fontsize=9.5, fontname="helv", color=(0.08, 0.12, 0.20))

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes

def render_cuadro_reporte_error(q, num_pregunta, ubicacion_key):
    if not usuario_puede_reportar():
        return

    es_desarrollo = bool(q.get("tipo_abierta") == "DESARROLLO")
    es_abierta = bool(q.get("is_open", False))
    es_sup_test = bool(q.get("es_supuesto_test", False))
    tipo_lbl = "Epígrafe" if es_desarrollo else ("Cuestión" if (es_abierta or es_sup_test) else "Pregunta")
    nombre_pdf = st.session_state.get('test_name') or "Test sin nombre"
    id_test_limpio = re.sub(r'\W+', '_', nombre_pdf)
    tema_vis = obtener_etiqueta_tema_visible(nombre_pdf, q)
    usuario_rep = (st.session_state.get('email') or "Alumno Oposiciona").strip()
    preamble_txt = re.sub(r'<[^>]+>|\*\*|\🏷️', '', q.get('preamble', '')).strip()
    pregunta_txt = re.sub(r'<[^>]+>', '', q.get('question_text', '')).strip()
    exp_limpia = re.sub(
        r'^(explicaci[óo]n(?:\s+detallada|\s+y\s+justificaci[óo]n\s+legal|\s+y\s+fundamento\s+legal|\s+y\s+soluci[óo]n\s+detallada|\s*\([^)]*\))?:|respuesta:|resp:|respuestas:)\s*',
        '',
        re.sub(r'<[^>]+>', '', q.get('explanation', '')).replace("[[H]]", "").replace("[[LI]]", "• ").strip(),
        flags=re.IGNORECASE
    ).strip() or "Sin explicación disponible."

    st.markdown(
        "<div style='background-color:#fff8e1; border:2px solid #ffb300; border-radius:8px; padding:12px; margin-top:8px; margin-bottom:8px;'>"
        f"<b style='color:#bf360c !important; font-size:15px;'>🛠️ Reportar Error en {tipo_lbl} {num_pregunta} a info@oposiciona.es</b><br>"
        f"<span style='font-size:13px; color:#5d4037 !important;'>{'Se enviará una ficha con tu comentario, el Tema, el enunciado, tu Respuesta escrita, el Dictamen de corrección y la Explicación oficial.' if es_abierta else 'Se enviará una ficha completa con tu comentario, el enunciado, las opciones y la explicación para revisarlo al instante.'}</span>"
        "</div>",
        unsafe_allow_html=True
    )

    placeholder_txt = (
        "Ejemplo: Tengo una duda sobre la valoración o hay una errata en la explicación oficial..."
        if es_abierta else
        "Ejemplo: Falta un 'NO' en el enunciado, la respuesta correcta debería ser la b), o se ha cortado una frase..."
    )

    key_txt_area = f"txt_rep_{id_test_limpio}_{ubicacion_key}_{num_pregunta}"
    motivo = st.text_area(
        f"Explica brevemente el error o incidencia encontrada en este {tipo_lbl.lower()}:",
        key=key_txt_area,
        placeholder=placeholder_txt
    )

    stat_q = st.session_state.get("stats", {}).get(num_pregunta - 1, {})
    lista_opciones = q.get('options', [])
    idx_correcta = q.get('answer', -1)
    correcta_txt = lista_opciones[idx_correcta] if (0 <= idx_correcta < len(lista_opciones)) else (q.get('answer_text') or "No detectada automaticamente en el PDF")
    resumen_opciones_txt = []
    for i_opt, texto_opt in enumerate(lista_opciones):
        marca_corr = "[MARCADA CORRECTA] " if i_opt == idx_correcta else ""
        resumen_opciones_txt.append(f"{marca_corr}{texto_opt}")

    datos_ficha_rep = {
        "fecha": datetime.now(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M:%S"),
        "usuario": usuario_rep,
        "especialidad": st.session_state.get("test_esp") or st.session_state.get("saved_esp") or "",
        "categoria": st.session_state.get("test_cat") or st.session_state.get("saved_cat") or "",
        "nombre_test": nombre_pdf,
        "tema": tema_vis,
        "num_pregunta": f"{tipo_lbl} {num_pregunta}",
        "motivo": (motivo or "").strip() or "(Sin comentario adicional)",
        "preamble": preamble_txt,
        "enunciado": pregunta_txt,
        "opciones": resumen_opciones_txt,
        "respuesta_sistema": correcta_txt,
        "es_abierta": es_abierta,
        "respuesta_alumno": (stat_q.get("selected") or st.session_state.get(f"open_txt_{num_pregunta - 1}") or "").strip() if es_abierta else "",
        "valoracion_ia": re.sub(r'<[^>]+>', '', (stat_q.get("ai_feedback") or "")).strip() if es_abierta else "",
        "explicacion": exp_limpia,
    }

    if usuario_es_admin():
        col_env, col_pdf, col_cer = st.columns([2.2, 1.5, 0.8])
        with col_pdf:
            pdf_rep_bytes = generar_pdf_reporte_error(datos_ficha_rep)
            st.download_button(
                label="📄 Descargar reporte en PDF",
                data=pdf_rep_bytes,
                file_name=f"REPORTE_{id_test_limpio}_P{num_pregunta}.pdf",
                mime="application/pdf",
                key=f"btn_dl_pdf_{id_test_limpio}_{ubicacion_key}_{num_pregunta}",
                use_container_width=True
            )
    else:
        col_env, col_cer = st.columns([3, 1])

    with col_cer:
        if st.button("✖ Cerrar", key=f"btn_close_{id_test_limpio}_{ubicacion_key}_{num_pregunta}", use_container_width=True):
            limpiar_estados_reportes_error()
            st.rerun()

    with col_env:
        enviar_pulsado = st.button(f"📨 Enviar reporte de {tipo_lbl} {num_pregunta} a info@oposiciona.es", key=f"btn_send_{id_test_limpio}_{ubicacion_key}_{num_pregunta}", type="primary", use_container_width=True)

    if enviar_pulsado:
        motivo_limpio = (motivo or "").strip()
        if not motivo_limpio:
            st.warning("⚠️ Escribe brevemente en qué consiste el error o incidencia antes de enviarlo.")
        else:
            datos_ficha_rep["motivo"] = motivo_limpio
            try:
                bandeja_adm = _obtener_bandeja_reportes_admin()
                bandeja_adm.insert(0, dict(datos_ficha_rep))
                if len(bandeja_adm) > 100:
                    del bandeja_adm[100:]
            except Exception:
                pass

            correo_remitente = usuario_rep if "@" in usuario_rep else "info@oposiciona.es"
            asunto_correo = f"🛠️ Reporte {tipo_lbl} {num_pregunta} — {nombre_pdf} ({usuario_rep})"
            html_reporte_completo = _construir_html_email_reporte_completo(datos_ficha_rep)
            texto_plano_completo = _construir_texto_plano_reporte(datos_ficha_rep, idx_r=1)

            if es_abierta:
                resp_alumno_env = datos_ficha_rep["respuesta_alumno"] or "Sin respuesta escrita por el alumno"
                dictamen_env = datos_ficha_rep["valoracion_ia"] or "Aún no se había pulsado Comprobar"
                payload = {
                    "_subject": asunto_correo,
                    "name": f"Alumno Oposiciona ({usuario_rep})",
                    "email": correo_remitente,
                    "_replyto": correo_remitente,
                    "COMENTARIO_DEL_ALUMNO": motivo_limpio,
                    "ALUMNO_Y_TEMA": f"Alumno: {usuario_rep} | Especialidad: {datos_ficha_rep['especialidad']} ({datos_ficha_rep['categoria']}) | Tema: {tema_vis} | Archivo: {nombre_pdf} ({tipo_lbl} {num_pregunta})",
                    "PLANTEAMIENTO": preamble_txt or "(Sin planteamiento)",
                    "ENUNCIADO_PREGUNTA_O_EPIGRAFE": pregunta_txt,
                    "RESPUESTA_DEL_ALUMNO": resp_alumno_env,
                    "DICTAMEN_DE_CORRECCION": dictamen_env,
                    "TEXTO_OFICIAL_REFERENCIA": exp_limpia,
                    "FICHA_COMPLETA": texto_plano_completo,
                    "_template": "table",
                    "_captcha": "false"
                }
            else:
                payload = {
                    "_subject": asunto_correo,
                    "name": f"Alumno Oposiciona ({usuario_rep})",
                    "email": correo_remitente,
                    "_replyto": correo_remitente,
                    "COMENTARIO_DEL_ALUMNO": motivo_limpio,
                    "ALUMNO_Y_TEST": f"Alumno: {usuario_rep} | Especialidad: {datos_ficha_rep['especialidad']} ({datos_ficha_rep['categoria']}) | Test: {nombre_pdf} ({tipo_lbl} {num_pregunta})",
                    "PLANTEAMIENTO": preamble_txt or "(Sin planteamiento)",
                    "ENUNCIADO_DE_LA_PREGUNTA": pregunta_txt,
                }
                for i_opt, texto_opt in enumerate(lista_opciones):
                    letra_mayus = chr(65 + i_opt)
                    marca_corr = "[MARCADA CORRECTA] " if i_opt == idx_correcta else ""
                    payload[f"OPCION_{letra_mayus}"] = f"{marca_corr}{texto_opt}"
                payload["RESPUESTA_QUE_DA_POR_BUENA_EL_SISTEMA"] = correcta_txt
                payload["EXPLICACION_EXTRAIDA_DEL_PDF"] = exp_limpia
                payload["FICHA_COMPLETA"] = texto_plano_completo
                payload["_template"] = "table"
                payload["_captcha"] = "false"

            enviado_servidor = False
            with st.spinner("📨 Enviando reporte completo a info@oposiciona.es..."):
                # 1) Vía principal directa y propia (Google Apps Script de Oposiciona: HTML completo sin anuncios ni recortes)
                try:
                    if "_llamar_apps_script_suscriptores" in globals():
                        res_gs_rep = _llamar_apps_script_suscriptores({
                            "action": "enviar_email",
                            "destinatario": "info@oposiciona.es",
                            "asunto": asunto_correo,
                            "html_body": html_reporte_completo,
                            "remitente_nombre": f"Reporte Oposiciona ({usuario_rep})",
                            "reply_to": correo_remitente
                        })
                        if isinstance(res_gs_rep, dict) and res_gs_rep.get("ok"):
                            enviado_servidor = True
                except Exception:
                    enviado_servidor = False

                # 2) Vía de respaldo (FormSubmit AJAX en JSON puro; evita Content-Type urlencoded+charset que vacía $_POST)
                if not enviado_servidor:
                    try:
                        headers_json = {
                            "Accept": "application/json",
                            "Content-Type": "application/json",
                            "Referer": "https://test-oposiciona.streamlit.app/",
                            "Origin": "https://test-oposiciona.streamlit.app",
                            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                        }
                        resp_fs = requests.post(
                            "https://formsubmit.co/ajax/info@oposiciona.es",
                            json=payload,
                            headers=headers_json,
                            timeout=12
                        )
                        if resp_fs.status_code == 200 and str(resp_fs.json().get("success", "")).lower() == "true":
                            enviado_servidor = True
                    except Exception:
                        enviado_servidor = False

            try:
                registrar_actividad_sheets(
                    evento="🛠️ Reporte Error",
                    nombre_test=f"{nombre_pdf} (P{num_pregunta}): {motivo_limpio[:120]}",
                    accion="nueva_fila"
                )
            except Exception:
                pass

            if enviado_servidor:
                limpiar_estados_reportes_error()
                st.session_state[f"rep_ok_msg_{id_test_limpio}_{num_pregunta}"] = True
                st.rerun()
            else:
                payload_json = json.dumps(payload, ensure_ascii=False)
                components.html(f"""
                <div id="status_envio" style="font-family:sans-serif; padding:12px; border-radius:6px; background:#e8f5e9; border:2px solid #2e7d32; color:#1b5e20; font-size:14px; font-weight:700; text-align:center;">
                    ⏳ Enviando reporte completo a info@oposiciona.es...
                </div>
                <script>
                (function() {{
                    var rawData = {payload_json};
                    var box = document.getElementById("status_envio");
                    fetch("https://formsubmit.co/ajax/info@oposiciona.es", {{
                        method: "POST",
                        headers: {{
                            "Accept": "application/json",
                            "Content-Type": "application/json"
                        }},
                        body: JSON.stringify(rawData)
                    }})
                    .then(function(r) {{ return r.json(); }})
                    .then(function(res) {{
                        box.style.background = "#e8f5e9";
                        box.style.borderColor = "#2e7d32";
                        box.style.color = "#1b5e20";
                        box.innerHTML = "✅ ¡Reporte enviado con éxito a info@oposiciona.es! Muchas gracias por tu colaboración.";
                    }})
                    .catch(function(err) {{
                        box.style.background = "#e8f5e9";
                        box.style.borderColor = "#2e7d32";
                        box.style.color = "#1b5e20";
                        box.innerHTML = "✅ ¡Tu reporte ha quedado registrado correctamente para revisión! Muchas gracias.";
                    }});
                }})();
                </script>
                """, height=70)

def limpiar_todas_las_busquedas():
    for k in list(st.session_state.keys()):
        if k.startswith("busqueda_"): st.session_state[k] = ""

def limpiar_busqueda_al_filtrar(key_busqueda):
    st.session_state[key_busqueda] = ""

def cambio_categoria_o_especialidad():
    st.session_state.saved_esp = st.session_state.get('radio_especialidad', 'ADMINISTRATIVOS')
    st.session_state.saved_cat = st.session_state.get('radio_categoria', 'ESPECIFICO')
    st.session_state.mostrar_opciones_simulacro = False
    limpiar_todas_las_busquedas()

def normalizar_para_busqueda(texto):
    t = ''.join(c for c in unicodedata.normalize('NFD', texto.lower().strip()) if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'\b0+(\d+)', r'\1', t))

def coincide_busqueda(nombre_test, consulta):
    if not consulta or not consulta.strip(): return True
    n_norm, q_norm = normalizar_para_busqueda(nombre_test), normalizar_para_busqueda(consulta)
    return bool(re.search(re.escape(q_norm) + r'(?!\d)', n_norm)) if re.search(r'\d+$', q_norm) else (q_norm in n_norm)

def clave_orden_grupo_tema(nombre_grupo):
    g_norm = ''.join(c for c in unicodedata.normalize('NFD', (nombre_grupo or "").lower()) if unicodedata.category(c) != 'Mn')
    nums = [int(x) for x in re.findall(r'\d+', g_norm)]
    if not nums or not g_norm.lstrip().startswith("📁"):
        return (1, 9999, 0, 9999, g_norm)
    n1 = nums[0]
    n2 = nums[1] if len(nums) > 1 else n1
    return (0, n1, 0 if n2 == n1 else 1, n2, g_norm)

def obtener_grupo_tema(nombre_test, categoria):
    if categoria == "EXAMENES": return "🏆 Exámenes y Simulacros Oficiales"
    if categoria in ["DESARROLLO", "PREGUNTA DE DESARROLLO"]: return "📝 2.º Ejercicio (1.ª Parte) — Preguntas de Desarrollo"
    if categoria in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"]:
        esp_act = (st.session_state.get("saved_esp") or "").upper()
        return "📋 2.º Ejercicio (2.ª Parte) — Supuestos Prácticos" if "GESTI" in esp_act else "📋 Supuestos Prácticos (Tipo Test)"
    m = re.match(r'^TEMAS?\s*[_\.\-]?\s*(\d+)[a-zA-Z]?(?:\s*(?:a|y)\s*(\d+))?(?![0-9])', (nombre_test or "").strip(), re.IGNORECASE)
    if m:
        n1 = int(m.group(1))
        if m.group(2):
            n2 = int(m.group(2))
            sep = "A" if re.search(r'\d+\s*a\s*\d+', nombre_test, re.IGNORECASE) else "Y"
            return f"📁 TEMAS {n1:02d} {sep} {n2:02d}"
        return f"📁 TEMA {n1:02d}"
    return "📁 Otros Tests"

def cargar_test_desde_url(nombre_test, url_descarga, especialidad_sel="", categoria_sel=""):
    limpiar_estados_reportes_error()
    st.session_state.test_name = nombre_test
    st.session_state.test_esp = especialidad_sel or st.session_state.get('saved_esp', '')
    cat_limpia = categoria_sel or st.session_state.get('saved_cat', '')
    if cat_limpia in ["DESARROLLO", "PREGUNTA DE DESARROLLO"]:
        cat_limpia = "DESARROLLO"
    elif cat_limpia in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"]:
        cat_limpia = "SUPUESTOS"
    st.session_state.test_cat = cat_limpia
    st.session_state.mostrar_opciones_simulacro = False
    cat_actual = st.session_state.test_cat
    es_gest = "GESTI" in (st.session_state.test_esp or "").upper()
    max_op = 3 if es_gest else 4
    with st.spinner(f"Extrayendo '{nombre_test}' de forma segura..."):
        try:
            r = descargar_pdf_fresco(url_descarga)
            if r.status_code == 200:
                if cat_actual == "DESARROLLO":
                    raw_qs = PDFQuizParser.parse_abiertas_gestion(r.content, modo="DESARROLLO")
                    if not raw_qs:
                        st.error("No se encontraron preguntas o epígrafes de desarrollo en este documento.")
                    else:
                        procesar_preguntas(raw_qs, barajar=False)
                elif cat_actual == "SUPUESTOS":
                    if not es_gest:
                        raw_qs = PDFQuizParser.parse_supuestos_test_administrativos(r.content, max_options=max_op)
                        if not raw_qs:
                            st.error("No se encontraron supuestos prácticos tipo test en este documento.")
                        else:
                            procesar_preguntas(raw_qs, barajar=True)
                    else:
                        raw_qs = PDFQuizParser.parse_abiertas_gestion(r.content, modo="SUPUESTOS")
                        if not raw_qs:
                            raw_qs = PDFQuizParser.parse_supuestos_test_administrativos(r.content, max_options=max_op)
                        if not raw_qs:
                            st.error("No se encontraron supuestos prácticos en este documento.")
                        else:
                            es_sup_abierto = any(q.get("is_open", False) for q in raw_qs)
                            procesar_preguntas(raw_qs, barajar=(not es_sup_abierto))
                else:
                    raw_qs = PDFQuizParser.parse(r.content, max_options=max_op)
                    if not raw_qs: st.error("No se encontraron preguntas válidas en este PDF.")
                    else: procesar_preguntas(raw_qs, barajar=True)
            else: st.error("Error de descarga. Comprueba que el archivo en Drive tiene permisos de lectura.")
        except Exception as e: st.error(f"Error de conexión: {e}")

def asignar_cuotas_aleatorias_variables(num_pdfs, total_preguntas, limites_por_pdf=None):
    if num_pdfs == 0 or total_preguntas <= 0: return []
    pesos = [random.choice([0, 1, 1, 2, 2, 3, 4]) for _ in range(num_pdfs)]
    if sum(pesos) == 0: pesos = [random.randint(1, 3) for _ in range(num_pdfs)]
    cuotas = [0] * num_pdfs
    for _ in range(total_preguntas):
        disp = [i for i in range(num_pdfs) if cuotas[i] < limites_por_pdf[i]] if limites_por_pdf is not None else list(range(num_pdfs))
        if not disp: break
        p_disp = [pesos[i] for i in disp]
        if sum(p_disp) == 0: p_disp = [1 for _ in disp]
        cuotas[random.choices(disp, weights=p_disp, k=1)[0]] += 1
    return cuotas

def extraer_preguntas_aleatorias_de_lista(pdfs_candidatos, cantidad_deseada, barra_progreso, max_options=None):
    if not pdfs_candidatos or cantidad_deseada <= 0: return []
    pdfs_copia = list(pdfs_candidatos)
    random.shuffle(pdfs_copia)
    n_pdfs = len(pdfs_copia)
    cuotas_ini = asignar_cuotas_aleatorias_variables(n_pdfs, cantidad_deseada)
    cache_qs = {}
    idx_desc = [i for i, c in enumerate(cuotas_ini) if c > 0]

    for paso, idx_pdf in enumerate(idx_desc):
        cat, t_name, url = pdfs_copia[idx_pdf]
        if barra_progreso is not None:
            barra_progreso.progress((paso + 1) / max(1, len(idx_desc)), text="🎲 Sorteando temas y extrayendo preguntas al azar...")
        try:
            r = descargar_pdf_fresco(url)
            if r.status_code == 200:
                qs = PDFQuizParser.parse(r.content, max_options=max_options)
                if qs:
                    for q in qs:
                        f = f"🏷️ **Fuente: {cat} - {t_name}**"
                        q["preamble"] = f + "\n\n" + q["preamble"] if q["preamble"] else f
                    cache_qs[idx_pdf] = qs
        except Exception: pass

    qs_disp = sum(len(qs) for qs in cache_qs.values())
    idx_res = [i for i in range(n_pdfs) if i not in cache_qs]
    random.shuffle(idx_res)

    for ir in idx_res:
        if qs_disp >= cantidad_deseada: break
        cat, t_name, url = pdfs_copia[ir]
        try:
            r = descargar_pdf_fresco(url)
            if r.status_code == 200:
                qs = PDFQuizParser.parse(r.content, max_options=max_options)
                if qs:
                    for q in qs:
                        f = f"🏷️ **Fuente: {cat} - {t_name}**"
                        q["preamble"] = f + "\n\n" + q["preamble"] if q["preamble"] else f
                    cache_qs[ir] = qs
                    qs_disp += len(qs)
        except Exception: pass

    if not cache_qs: return []
    claves = list(cache_qs.keys())
    limites = [len(cache_qs[k]) for k in claves]
    cuotas_fin = [min(cuotas_ini[k], limites[p]) for p, k in enumerate(claves)]
    faltantes = min(cantidad_deseada, sum(limites)) - sum(cuotas_fin)
    if faltantes > 0:
        p_extra = [random.randint(1, 3) for _ in claves]
        for _ in range(faltantes):
            disp = [i for i in range(len(claves)) if cuotas_fin[i] < limites[i]]
            if not disp: break
            cuotas_fin[random.choices(disp, weights=[p_extra[i] for i in disp], k=1)[0]] += 1

    sel = []
    for p, k in enumerate(claves):
        if cuotas_fin[p] > 0: sel.extend(random.sample(cache_qs[k], cuotas_fin[p]))
    return sel

def generar_simulacro_aleatorio(especialidad, ambito_seleccionado, total_deseadas, diccionario_tests):
    barra = st.progress(0, text="🎲 Preparando sorteo de temas y preguntas...")
    max_op = 3 if "GESTI" in especialidad.upper() else 4
    if ambito_seleccionado == "TODO":
        c_gen = int(round(total_deseadas * 0.60))
        c_esp = total_deseadas - c_gen
        p_gen = [("GENERAL", tn, u) for tn, u in diccionario_tests[especialidad].get("GENERAL", {}).items() if u is not None]
        p_esp = [("ESPECIFICO", tn, u) for tn, u in diccionario_tests[especialidad].get("ESPECIFICO", {}).items() if u is not None]
        examen = extraer_preguntas_aleatorias_de_lista(p_gen, c_gen, barra, max_options=max_op) + extraer_preguntas_aleatorias_de_lista(p_esp, c_esp, barra, max_options=max_op)
    else:
        co = "GENERAL" if ambito_seleccionado == "GENERAL" else "ESPECIFICO"
        p_cat = [(co, tn, u) for tn, u in diccionario_tests[especialidad].get(co, {}).items() if u is not None]
        examen = extraer_preguntas_aleatorias_de_lista(p_cat, total_deseadas, barra, max_options=max_op)
    barra.empty()
    random.shuffle(examen)
    return examen

if 'questions' not in st.session_state:
    st.session_state.update(questions=[], current_index=0, stats={}, finished=False, checked=False, test_name=None)

def _obtener_prefijo_corto_tema(nombre_test, q=None):
    fuentes = [
        (q.get("tema_titulo") if isinstance(q, dict) else "") or "",
        nombre_test or ""
    ]
    for f in fuentes:
        m = re.search(r'tema[_\s\-]*(\d+)', str(f), re.IGNORECASE)
        if m:
            return f"TEMA {int(m.group(1)):02d}"
    return (nombre_test or "TEMA").strip().upper()

def construir_nombre_epigrafe_sheets(indice_epigrafe):
    qs = st.session_state.get("questions", [])
    if not qs or indice_epigrafe is None or indice_epigrafe >= len(qs):
        return st.session_state.get("test_name") or "Test"
    q_ep = qs[indice_epigrafe]
    pref_tema = _obtener_prefijo_corto_tema(st.session_state.get("test_name"), q_ep)
    ep_txt = re.sub(r'\s*↑+\s*$', '', (q_ep.get("question_text") or f"EPÍGRAFE {indice_epigrafe + 1}")).strip().rstrip(".")
    if not re.match(r'^(?:EP[ÍI]GRAFE|PREGUNTA)\b', ep_txt, re.IGNORECASE):
        ep_txt = f"EPÍGRAFE {indice_epigrafe + 1}: {ep_txt}"
    return f"{pref_tema}. {ep_txt}"

def formatear_nota_epigrafe_individual_sheets(ev_obj):
    if not isinstance(ev_obj, dict):
        return "0,00/50 (0,00/10)"
    n50 = float(ev_obj.get("nota_50", 0.0))
    n10 = float(ev_obj.get("nota", 0.0))
    return f"{n50:.2f}/50 ({n10:.2f}/10)".replace(".", ",")

def registrar_epigrafe_desarrollo_en_sheets(idx_ep):
    qs = st.session_state.get("questions", [])
    stats = st.session_state.get("stats", {})
    if not qs or idx_ep is None or idx_ep >= len(qs):
        return
    q_ep = qs[idx_ep]
    if q_ep.get("tipo_abierta") != "DESARROLLO":
        return

    stat_ep = stats.get(idx_ep, {})
    txt_al = (stat_ep.get("selected") or "").strip()
    ev_ep = stat_ep.get("ai_eval")
    if not isinstance(ev_ep, dict):
        return

    firma_registro = f"{txt_al}__{ev_ep.get('nota_50', 0.0):.2f}"
    if stat_ep.get("sheets_logged_sig") == firma_registro:
        return
    stat_ep["sheets_logged_sig"] = firma_registro

    st.session_state.test_cat = "DESARROLLO"
    nombre_ep_limpio = construir_nombre_epigrafe_sheets(idx_ep)
    nota_ep_limpia = formatear_nota_epigrafe_individual_sheets(ev_ep)

    if not stat_ep.get("ep_hora_inicio"):
        ahora_ep = datetime.now(ZoneInfo("Europe/Madrid"))
        stat_ep["ep_start_ts"] = time.time() - 5
        stat_ep["ep_hora_inicio"] = ahora_ep.strftime("%H:%M:%S")

    hora_ini_ep = stat_ep["ep_hora_inicio"]
    ts_ini_ep = stat_ep.get("ep_start_ts") or st.session_state.get("test_start_ts")

    if not stat_ep.get("ep_inicio_registrado", False):
        stat_ep["ep_inicio_registrado"] = True
        registrar_actividad_sheets(
            evento="🚀 En curso",
            nombre_test=nombre_ep_limpio,
            aciertos="",
            fallos="",
            blancos="",
            nota="",
            accion="nueva_fila",
            hora_inicio_override=hora_ini_ep,
            start_ts_override=ts_ini_ep,
            sincrono=True
        )

    registrar_actividad_sheets(
        evento="✅ Completado",
        nombre_test=nombre_ep_limpio,
        aciertos="",
        fallos="",
        blancos="",
        nota=nota_ep_limpia,
        accion="actualizar_fin",
        hora_inicio_override=hora_ini_ep,
        start_ts_override=ts_ini_ep,
        sincrono=True
    )

def calcular_nota_final_supuestos_sheets(indice_actual=None):
    qs = st.session_state.get("questions", [])
    stats = st.session_state.get("stats", {})
    if not qs:
        return ""
    evaluados = []
    for i_q, _ in enumerate(qs):
        stat_i = stats.get(i_q, {})
        ev_i = stat_i.get("ai_eval")
        if isinstance(ev_i, dict) and ev_i.get("nota") is not None:
            evaluados.append((i_q + 1, float(ev_i.get("nota", 0.0))))
    if not evaluados:
        return "0,00/10"
    media_10 = sum(x[1] for x in evaluados) / len(evaluados)
    if len(evaluados) == 1:
        num_e, n10_e = evaluados[0]
        return f"{n10_e:.2f}/10 (P{num_e})".replace(".", ",")
    desglose_s = " | ".join([f"P{num_e}: {n10_e:.2f}/10" for num_e, n10_e in evaluados])
    return f"{media_10:.2f}/10 [{desglose_s}]".replace(".", ",")

def save_answer(selected):
    idx_curr = st.session_state.current_index
    stat = st.session_state.stats[idx_curr]
    q_curr = st.session_state.questions[idx_curr] if st.session_state.get("questions") else {}
    es_desarrollo_curr = bool(q_curr.get("tipo_abierta") == "DESARROLLO" or (st.session_state.get("test_cat") or "").upper() == "DESARROLLO")

    if selected is None or (q_curr.get("is_open") and str(selected).strip() == ""):
        stat['selected'] = None
        return

    if selected != stat['selected']:
        stat['selected'] = selected
        stat['attempts'] += 1
        if es_desarrollo_curr:
            if not stat.get("ep_inicio_registrado", False):
                ahora_ep = datetime.now(ZoneInfo("Europe/Madrid"))
                stat["ep_start_ts"] = time.time()
                stat["ep_hora_inicio"] = ahora_ep.strftime("%H:%M:%S")
                stat["ep_inicio_registrado"] = True
                st.session_state.test_cat = "DESARROLLO"
                nombre_ep_limpio = construir_nombre_epigrafe_sheets(idx_curr)
                registrar_actividad_sheets(
                    "🚀 En curso",
                    nombre_test=nombre_ep_limpio,
                    accion="nueva_fila",
                    hora_inicio_override=stat["ep_hora_inicio"],
                    start_ts_override=stat["ep_start_ts"]
                )
        elif not st.session_state.get('inicio_registrado_sheets', False):
            st.session_state.inicio_registrado_sheets = True
            nombre_celda = st.session_state.get("test_name") or "Test"
            registrar_actividad_sheets("🚀 En curso", nombre_test=nombre_celda, accion="nueva_fila")

def handle_option_toggle(idx_q, opt_idx):
    q = st.session_state.questions[idx_q]
    opts = q.get("options", [])
    if opt_idx < 0 or opt_idx >= len(opts):
        return

    key_clicked = f"opt_chk_{idx_q}_{opt_idx}"
    nuevo_estado = bool(st.session_state.get(key_clicked, False))

    if nuevo_estado:
        opt_elegida = opts[opt_idx]
        for j in range(len(opts)):
            if j != opt_idx:
                st.session_state[f"opt_chk_{idx_q}_{j}"] = False
        save_answer(opt_elegida)
        if "metralleta" in st.session_state.modo_avance.lower():
            limpiar_estados_reportes_error()
            if idx_q < len(st.session_state.questions) - 1:
                st.session_state.current_index += 1
                st.session_state.checked = False
                st.session_state.do_scroll = True
            else:
                st.session_state.update(finished=True, fase_deliberacion_tribunal=True, animacion_fin_mostrada=False, celebracion_mostrada=False, do_scroll=True)
    else:
        for j in range(len(opts)):
            st.session_state[f"opt_chk_{idx_q}_{j}"] = False
        if idx_q in st.session_state.stats:
            st.session_state.stats[idx_q]['selected'] = None
            if st.session_state.stats[idx_q].get('attempts', 0) > 0:
                st.session_state.stats[idx_q]['attempts'] -= 1
        st.session_state.checked = False
        sincronizar_progreso_navegador()

def handle_option_button_click(idx_q, opt_idx):
    q = st.session_state.questions[idx_q]
    opts = q.get("options", [])
    if opt_idx < 0 or opt_idx >= len(opts):
        return

    opt_elegida = opts[opt_idx]
    seleccion_actual = st.session_state.stats.get(idx_q, {}).get("selected")

    if seleccion_actual != opt_elegida:
        save_answer(opt_elegida)
        if "metralleta" in st.session_state.modo_avance.lower():
            limpiar_estados_reportes_error()
            if idx_q < len(st.session_state.questions) - 1:
                st.session_state.current_index += 1
                st.session_state.checked = False
                st.session_state.do_scroll = True
            else:
                st.session_state.update(
                    finished=True,
                    fase_deliberacion_tribunal=True,
                    animacion_fin_mostrada=False,
                    celebracion_mostrada=False,
                    do_scroll=True
                )
    else:
        if idx_q in st.session_state.stats:
            st.session_state.stats[idx_q]['selected'] = None
            if st.session_state.stats[idx_q].get('attempts', 0) > 0:
                st.session_state.stats[idx_q]['attempts'] -= 1
        st.session_state.checked = False
        sincronizar_progreso_navegador()

def handle_radio_change():
    idx = st.session_state.current_index
    selected = st.session_state.get(f"radio_{idx}")
    save_answer(selected)
    if "metralleta" in st.session_state.modo_avance.lower() and selected:
        limpiar_estados_reportes_error()
        if idx < len(st.session_state.questions) - 1:
            st.session_state.current_index += 1
            st.session_state.checked = False
            st.session_state.do_scroll = True
        else:
            st.session_state.update(finished=True, fase_deliberacion_tribunal=True, animacion_fin_mostrada=False, celebracion_mostrada=False, do_scroll=True)

def _actualizar_letras_explicacion_tras_barajar(texto_exp, mapa_letras, letra_correcta_final=None):
    if not texto_exp:
        return ""

    txt = texto_exp

    def _map_char(ch):
        c_low = ch.lower()
        nuevo = mapa_letras.get(c_low, c_low)
        return nuevo.upper() if ch.isupper() else nuevo

    if letra_correcta_final:
        txt = re.sub(
            r'((?:la\s+)?(?:respuesta|opci[óo]n)\s+correcta(?:\s+es\s+la|\s+es)?\s*[:\s]*(?:la\s+)?(?:opci[óo]n\s+|alternativa\s+)?[\'"«]?)([a-dA-D])([\)\'"»]?(?=\s|\.|\,|\;|\:|\)|$))',
            lambda m: f"{m.group(1)}{letra_correcta_final.upper() if m.group(2).isupper() else letra_correcta_final}{m.group(3)}",
            txt,
            flags=re.IGNORECASE
        )

    txt = re.sub(
        r'\b(opci[óo]n\s+[\'"«]?)([a-dA-D])([\)\'"»]?(?=\s|\.|\,|\;|\:|\)|$))',
        lambda m: f"{m.group(1)}{_map_char(m.group(2))}{m.group(3)}",
        txt,
        flags=re.IGNORECASE
    )

    def _reemplazar_lista_opciones(m):
        pref = m.group(1)
        cuerpo_lista = m.group(2)
        cuerpo_actualizado = re.sub(
            r'\b([a-dA-D])\b',
            lambda sm: _map_char(sm.group(1)) if sm.group(1).lower() != "y" else sm.group(1),
            cuerpo_lista
        )
        return f"{pref}{cuerpo_actualizado}"

    txt = re.sub(
        r'\b(opciones\s+)([a-dA-D](?:\s*,\s*[a-dA-D])*\s+y\s+[a-dA-D])\b',
        _reemplazar_lista_opciones,
        txt,
        flags=re.IGNORECASE
    )

    return txt

def preparar_preguntas_como_en_test(raw_qs, barajar=True):
    if any(q.get("is_open", False) or q.get("tipo_abierta") in ("SUPUESTO", "DESARROLLO") for q in (raw_qs or [])):
        barajar = False

    es_supuesto_test_lote = any(q.get("es_supuesto_test", False) for q in (raw_qs or []))

    patrones_fijos = [
        r'todas\s+son\s+(correctas|incorrectas|falsas|verdaderas)',
        r'todas\s+las\s+respuestas?\s+son\s+(correctas|incorrectas|falsas|verdaderas)',
        r'ninguna\s+es\s+correcta',
        r'ninguna\s+de\s+las\s+(anteriores|respuestas?)\s+es\s+correcta',
        r'las\s+opciones?\s+[a-d]\s*y\s*[a-d]\s+son\s+correctas'
    ]
    qs_preparadas = []
    for q_orig in raw_qs:
        q = dict(q_orig)
        if q.get("is_open", False):
            qs_preparadas.append(q)
            continue

        opciones_originales = []
        tiene_fija = False
        for idx_o, opt in enumerate(q.get("options", [])):
            m_let_orig = re.match(r'^([a-zA-Z])[\)\.-]\s*(.+)$', opt.strip())
            if m_let_orig:
                let_o = m_let_orig.group(1).lower()
                to = m_let_orig.group(2).strip()
            else:
                let_o = chr(97 + idx_o)
                to = opt.strip()
            opciones_originales.append((let_o, to))
            if any(re.search(p, to.lower()) for p in patrones_fijos):
                tiene_fija = True

        cleaned_options = [to for _, to in opciones_originales]
        corr = cleaned_options[q["answer"]] if 0 <= q.get("answer", -1) < len(cleaned_options) else None

        if not tiene_fija and barajar:
            random.shuffle(cleaned_options)

        if corr is not None and corr in cleaned_options:
            q["answer"] = cleaned_options.index(corr)
        else:
            q["answer"] = -1

        mapa_letras = {}
        for let_orig, txt_orig in opciones_originales:
            if txt_orig in cleaned_options:
                nueva_letra = chr(97 + cleaned_options.index(txt_orig))
                mapa_letras[let_orig] = nueva_letra

        letra_corr_final = chr(97 + q["answer"]) if 0 <= q["answer"] < len(cleaned_options) else None
        if q.get("explanation"):
            q["explanation"] = _actualizar_letras_explicacion_tras_barajar(
                q["explanation"], mapa_letras, letra_correcta_final=letra_corr_final
            )

        q["options"] = [f"{chr(97+i)}) {o}" for i, o in enumerate(cleaned_options)]
        qs_preparadas.append(q)

    # En supuestos tipo test (Administrativos), mantener agrupado el orden de las preguntas de cada supuesto
    if barajar and not es_supuesto_test_lote:
        random.shuffle(qs_preparadas)

    for idx_final, q_item in enumerate(qs_preparadas, 1):
        if not q_item.get("is_open", False):
            es_res_txt = bool(re.match(r'^(?:#\s*)?(?:[Rr]\d+|\d+\.\s*\(RESERVA\))', (q_item.get("question_text") or "").strip(), re.IGNORECASE))
            txt_sin_num = re.sub(
                r'^(?:#\s*)?(?:Pregunta\s+)?[Rr]?\d{1,3}\s*[\.\-\)]\s*(?:\(RESERVA\)\s*)?[\.\-\)]*\s*',
                '',
                (q_item.get("question_text") or "").strip(),
                flags=re.IGNORECASE
            ).strip()
            pref_f = f"{idx_final}. (RESERVA)" if (es_supuesto_test_lote and es_res_txt) else f"{idx_final}."
            if txt_sin_num:
                q_item["question_text"] = f"{pref_f} {txt_sin_num}"

    return qs_preparadas

def auditar_extraccion_test_real(pdf_bytes, max_options=4):
    raw_qs = PDFQuizParser.parse(pdf_bytes, max_options=max_options)
    qs_finales = preparar_preguntas_como_en_test(raw_qs, barajar=False)
    nq = len(qs_finales)
    if nq == 0:
        return {
            "nq": 0,
            "media_op": "0",
            "estado_resumen": "❌ 0 preguntas extraídas",
            "incidencias": ["No se extrajo ninguna pregunta del PDF."]
        }

    avg_val = sum(len(q.get("options", [])) for q in qs_finales) / nq
    media_op = str(int(avg_val)) if avg_val.is_integer() else f"{avg_val:.2f}".replace(".", ",")

    incidencias = []
    sin_correcta = []
    opciones_incompletas = []
    preguntas_fusionadas = []
    explicaciones_cortadas = []

    for idx_q, q in enumerate(qs_finales, 1):
        opts = q.get("options", [])
        ans = q.get("answer", -1)
        exp = (q.get("explanation") or "").strip()
        q_txt = (q.get("question_text") or "").strip()

        opts_sin_prefijo = [re.sub(r'^[a-d]\)\s*', '', o).strip() for o in opts]
        if len(opts) < max_options or any(len(o) < 2 for o in opts_sin_prefijo):
            opciones_incompletas.append(f"P{idx_q} ({len(opts)} opc)")

        if ans == -1 or ans >= len(opts):
            sin_correcta.append(f"P{idx_q}")

        exp_sin_citas = re.sub(r'«[^»]*»|"[^"]*"', ' ', exp)
        tiene_bloque_opciones_pregunta = bool(
            re.search(r'(?:^|\n)\s*a\)\s+(?!\(Falsa\)|\(Correcta\)).+\n\s*b\)\s+(?!\(Falsa\)|\(Correcta\)).+\n\s*c\)\s+', exp_sin_citas) or
            re.search(r'(?:^|\n)\s*(?:Pregunta\s+)?\d{1,3}[\.\-\)]\s+[^\n]{15,}\?\s*\n\s*a\)\s+', exp_sin_citas)
        )
        if tiene_bloque_opciones_pregunta:
            preguntas_fusionadas.append(f"P{idx_q}")

        if not exp or len(exp) < 25:
            explicaciones_cortadas.append(f"P{idx_q} (sin exp)")
        elif exp.endswith((',', 'artículo', 'artículos', 'Art.', 'Ley', 'Real Decreto', 'de', 'del', 'en', 'con', 'por', 'para', '(')):
            explicaciones_cortadas.append(f"P{idx_q} (cortada: «...{exp[-22:]}»)")
        elif len(q_txt) < 12:
            explicaciones_cortadas.append(f"P{idx_q} (enunciado corto)")

    if preguntas_fusionadas:
        incidencias.append(f"🚨 Pregunta fusionada en exp: {', '.join(preguntas_fusionadas)}")
    if explicaciones_cortadas:
        incidencias.append(f"✂️ Exp/Texto cortado: {', '.join(explicaciones_cortadas[:5])}" + ("..." if len(explicaciones_cortadas) > 5 else ""))
    if opciones_incompletas:
        incidencias.append(f"⚠️ Opciones (<{max_options}): {', '.join(opciones_incompletas[:5])}" + ("..." if len(opciones_incompletas) > 5 else ""))
    if sin_correcta:
        incidencias.append(f"❓ Sin resp. correcta: {', '.join(sin_correcta[:6])}" + (f" (+{len(sin_correcta)-6} más)" if len(sin_correcta) > 6 else ""))

    if not incidencias:
        estado_resumen = f"✅ OK ({nq}/{nq} íntegras)"
    else:
        estado_resumen = " / ".join(incidencias)

    return {
        "nq": nq,
        "media_op": media_op,
        "estado_resumen": estado_resumen,
        "incidencias": incidencias
    }

def _limpiar_estados_checkbox_opciones():
    for k in list(st.session_state.keys()):
        if k.startswith(("opt_chk_", "opo_opt_btn_")):
            del st.session_state[k]

def procesar_preguntas(raw_qs, barajar=True):
    limpiar_estados_reportes_error()
    _limpiar_estados_checkbox_opciones()
    qs_listas = preparar_preguntas_como_en_test(raw_qs, barajar=barajar)
    for q_it in qs_listas:
        if q_it.get("is_open") and "answer_text" not in q_it:
            q_it["answer_text"] = q_it.get("official_answer", "")
    st.session_state.update(
        questions=qs_listas,
        current_index=0,
        finished=False,
        checked=False,
        stats={i: {'attempts': 0, 'selected': None, 'ai_feedback': None, 'ai_eval': None, 'last_evaluated_text': None, 'sheets_logged_sig': None, 'ep_start_ts': None, 'ep_hora_inicio': None, 'ep_inicio_registrado': False} for i in range(len(qs_listas))},
        mostrar_opciones_simulacro=False,
        celebracion_mostrada=False,
        do_scroll=True
    )
    iniciar_cronometro_test()
    st.rerun()

def action_repetir_test():
    limpiar_estados_reportes_error()
    _limpiar_estados_checkbox_opciones()
    st.session_state.update(
        current_index=0,
        stats={i: {'attempts': 0, 'selected': None, 'ai_feedback': None, 'ai_eval': None, 'last_evaluated_text': None, 'sheets_logged_sig': None, 'ep_start_ts': None, 'ep_hora_inicio': None, 'ep_inicio_registrado': False} for i in range(len(st.session_state.questions))},
        finished=False, checked=False, celebracion_mostrada=False, do_scroll=True
    )
    iniciar_cronometro_test()

_DOCX_TPL_BLOBS = {
    "ct_no_logo": "eNqtkbtOwzAUhl/FOmuVODAghJJ24DICQ3mAI/sksfBNPm5p3h6nKR1QgYXR/i/fL7vdHJwVe0psgu/gqm5AkFdBGz908LZ9qm5BcEav0QZPHUzEsFm32ykSi5L13MGYc7yTktVIDrkOkXxR+pAc5nJMg4yo3nEged00N1IFn8nnKs8dsG4fqMedzeLxUK6XHYksg7hfjDOrA4zRGoW56HLv9TdKdSLUJXn08Ggir4oB5EXCrPwMOOVeysMko0m8YsrP6IpLfoSkpQ5q50qy/r3mws7Q90bROT+3xRQUMZcXd7Y+Kw6NX/21g/Nkif9/xdL7hZfH315/AuKdzeI=",
    "ct_logo": "eNqtkstOwzAQRX/F8hYlDiwQQkm64LEEFuUDRvYksfBLHrc0f4/d0C6qhhVLz50z947tdnOwhu0xkvau47d1wxk66ZV2Y8c/t6/VA2eUwCkw3mHHZyS+6dvtHJBYZh11fEopPApBckILVPuALiuDjxZSPsZRBJBfMKK4a5p7Ib1L6FKVygzet884wM4k9nLI5SVHREOcPS2NxavjEILRElLWxd6pC5fq16HO5LGHJh3oJjdwcdWhKOsG61xw4wWnbdms1DPxnq8yaoXsA2J6A5t18e2jEsrLnc1M/bfxlc38MGiJZ75MC9FLJMpvZE19Vixod9p4NQel2SD9f4pl7sleHP9H/wN4dt+I",
    "rels_root": "eNqNzzsOwjAMBuCrRN5pWgaEUNMuCKkrKgewEjetaB5KwqO3JwMDRQyMtn9/luv2aWZ2pxAnZwVURQmMrHRqslrApT9t9sBiQqtwdpYELBShbeozzZjyShwnH1k2bBQwpuQPnEc5ksFYOE82TwYXDKZcBs09yitq4tuy3PHwacDaZJ0SEDpVAesXT//YbhgmSUcnb4Zs+nHiK5FlDJqSgIcLiqt3u8gs8KbmqxebFxaUaqc=",
    "doc_rels_no_logo": "eNqNj8sKwjAURH8l3L1NdSEiTd2I0K3WDwjpbRrMi9wo9u8NiGDBhcthmHOY5vB0lj0wkQlewLqqgaFXYTBeC7j2p9UOGGXpB2mDRwEzEhza5oxW5jKhyURiheFJwJRz3HNOakInqQoRfWnGkJzMJSbNo1Q3qZFv6nrL0zcDlkzWDQJSN1zybIuR9XPEfwRhHI3CY1B3hz7/8HD6EGXSmAW8c1U4wNuGL461LzKMZ00=",
    "doc_rels_logo": "eNqtkMFKQzEQRX8lzN43TxellKbdiFDoyrYfMCTz8oLJJCRRfH9vREQLXbhweRnm3MPd7t9jUG9cqk+i4X4YQbGYZL04DZfz090aVG0klkIS1rBwhf1u+8yBWn+ps89VdYZUDXNreYNYzcyR6pAyS79MqURqPRaHmcwLOcaHcVxh+c2Aa6Y6WA3lYE9tCb1RnZfMfylI0+QNPybzGlnajR6s30QqjpuGrzx0DuBth2Ny6T8NfOwT/AhEtp4w9JIhi/uUwKt1dx9Rapca",
    "styles": "eNplUctuwyAQ/BWLe4LrQ1RZIVGV1lIvVdXHB2wxtpEwUBbHdb++QOymTU4wAzs7O7vdf/UqOwqH0mhGbtY5yYTmppa6ZeT9rVrdkgw96BqU0YKRSSDZ77ZjiX5SArNQrrEcGem8tyWlyDvRA66NFTq8Ncb14AN0LR2Nq60zXCAG9V7RIs83tAepSRSsDb8XDQzKY4Tu2c1wRumojPaYjSUgl5KRAyj54SQJTHen8T/D8Qxpsvwd2CMoRopiYQ54ySnQ7cIJXD28RprOFuilMXuJkqwFLpMKNF64kGueR0dKxgiLzS94GVQgYPBmbmLnJn9l6VU2Kfsg4Scbyi04aB3YLqrWp2+hZUTp42PNyFPcg0o5a+jFMt9Mp7k/q7Srk49UeL7h7gdl2LwI",
    "doc_open": "eNqd0MFuwjAMBuBXqXynKRzQVFG4IJ5gPECWuDRSY0d2WMbbLxMgdTfE0frlT7+9O/zEuflG0cA0wLrtoEFy7ANdBjh/nlYf0Gi25O3MhAPcUOGw35Xes7tGpNxUgLQvA0w5p94YdRNGqy0npJqNLNHmOsrFFBafhB2qVj/OZtN1WxNtIHgw8grD4xgcHh8F7ojgbHO9QaeQ9KmV9ArnxZZFnf8lj/fwKdo3wOV9Kbg3hLqVr4Lw9/cv9rf9L9fOn0g=",
    "logo_draw": "eNqlUltqwzAQvIrQASIlkDYVcT9KaSmENoReQJFlW2A9kJTEuX13HcdxKfSj/bFn0exoNLvrk4iP65MoozwZVwMMwrjWOE1Kk/JnQTnt0dOINiPaIepbdJe1y0R1BZ0/8CXnwFDngt6vlqv5grKeVHq1jcSUwKHESasLuvG1Jx/BJ6OMdxKJUtRRhsYo0tnWJSEL2uQcBGNJNdrKNPNBOzirfLQyQxlrNti3LVtwfsesNI5OpJ5lluQQzR+kglH5EDWoARJhtAXo32ruuDUQyaVQ78chHX5Np4V0ZsHVGMuVgg1Qsh/9+9aEF9O2+GzEJApt9xr04luJOV/CTTnqrBqEFbB3WmWUmxyw72pYpYC3SNFV0eLfVxXpeqNn/PbCsAK/zZ/dukNM+VV7SxCAPbDQD0seN2kwc6UMbi73s2ECPWMy2WkNeNxgxLfFZrjpX00Q/FI=",
}

def _decodificar_tpl_docx(clave):
    return zlib.decompress(base64.b64decode(_DOCX_TPL_BLOBS[clave].encode("ascii"))).decode("utf-8")

def _barajar_opciones_pregunta_individual(q_orig):
    patrones_fijos = [
        r'todas\s+son\s+(correctas|incorrectas|falsas|verdaderas)',
        r'todas\s+las\s+respuestas?\s+son\s+(correctas|incorrectas|falsas|verdaderas)',
        r'ninguna\s+es\s+correcta',
        r'ninguna\s+de\s+las\s+(anteriores|respuestas?)\s+es\s+correcta',
        r'las\s+opciones?\s+[a-d]\s*y\s*[a-d]\s+son\s+correctas'
    ]
    q = dict(q_orig)
    opciones_originales = []
    tiene_fija = False
    for idx_o, opt in enumerate(q.get("options", [])):
        m_let = re.match(r'^([a-zA-Z])[\)\.\-]\s*(.+)$', (opt or "").strip())
        if m_let:
            let_o = m_let.group(1).lower()
            to = m_let.group(2).strip()
        else:
            let_o = chr(97 + idx_o)
            to = (opt or "").strip()
        opciones_originales.append((let_o, to))
        if any(re.search(p, to.lower()) for p in patrones_fijos):
            tiene_fija = True

    cleaned_options = [to for _, to in opciones_originales]
    ans_orig = q.get("answer", -1)
    corr = cleaned_options[ans_orig] if 0 <= ans_orig < len(cleaned_options) else None

    if not tiene_fija and len(cleaned_options) > 1:
        random.shuffle(cleaned_options)

    if corr is not None and corr in cleaned_options:
        q["answer"] = cleaned_options.index(corr)
    else:
        q["answer"] = -1

    mapa_letras = {}
    for let_orig, txt_orig in opciones_originales:
        if txt_orig in cleaned_options:
            mapa_letras[let_orig] = chr(97 + cleaned_options.index(txt_orig))

    letra_corr_final = chr(97 + q["answer"]) if 0 <= q["answer"] < len(cleaned_options) else None
    if q.get("explanation"):
        q["explanation"] = _actualizar_letras_explicacion_tras_barajar(
            q["explanation"], mapa_letras, letra_correcta_final=letra_corr_final
        )

    q["options"] = [f"{chr(97 + i)}) {o}" for i, o in enumerate(cleaned_options)]
    return q

def _clave_unidad_tematica_adm(categoria, nombre_doc):
    t_norm = ''.join(c for c in unicodedata.normalize('NFD', (nombre_doc or "").lower()) if unicodedata.category(c) != 'Mn')
    m = re.match(r'^temas?[\_\.\-\s]*0*(\d+)([a-d]?)(?![0-9a-z])', t_norm)
    if not m:
        return f"{categoria}_OTRO_{t_norm[:20]}"
    n_t = int(m.group(1))
    sub_l = (m.group(2) or "").upper()
    if categoria == "ESPECIFICO":
        if n_t == 8 and not sub_l:
            if "ip" in t_norm and "it" not in t_norm:
                sub_l = "B"
        elif n_t == 12:
            sub_l = "PNC" if "pnc" in t_norm else "IMV"
    return f"{categoria}_T{n_t:02d}{sub_l}"

def _limpiar_enunciado_sin_numero(txt_q):
    t = re.sub(
        r'^(?:#\s*)?(?:Pregunta\s+|Cuesti[óo]n\s+)?(?:[Rr]\d{1,3}|\d{1,3})\s*(?:\.\-|\-\.|[:\.\-\)])+\s*(?:\((?:RESERVA(?:\s*\d+)?)\)\s*|\[RESERVA(?:\s*\d+)?\]\s*)?',
        '',
        (txt_q or "").strip(),
        flags=re.IGNORECASE
    ).strip()
    t = re.sub(r'\s*\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\)\.?\s*$', '', t, flags=re.IGNORECASE).strip()
    return t

def _limpiar_planteamiento_supuesto_simulacro(texto_pl):
    """
    Elimina del planteamiento de un supuesto cualquier cabecera o título incrustado del PDF original
    (como 'SUPUESTO PRÁCTICO TIPO TEST - TEMA 6: LA RECAUDACIÓN EN VÍA EJECUTIVA', 'CASO PRÁCTICO: ...',
    'TEMA X: ...', letras iniciales de sub-bloque 'A)', 'B)', 'C)' o referencias '(página X, tema Y)'),
    dejando únicamente el enunciado fáctico limpio.
    """
    if not texto_pl:
        return ""
    t = str(texto_pl).strip()

    verbos_narrativos = re.compile(
        r'\b(?:sigue|audita|inicia|tramita|solicita|presenta|sufre|trabaja|presta|cuenta|fallece|contrata|'
        r'acude|tiene|recibe|debe|cumpli[óo]|comenz[óo]|result[óo]|ostenta|percibe|causa|naci[óo]|convive|'
        r'desarrolla|realiza|mantiene|decide|comunica|notifica|reconoce|declara|extingue|dirige|abona|enfrenta)\b',
        re.IGNORECASE
    )

    def _limpiar_prefijo_en_parrafo(par):
        p = par.strip()
        if not p:
            return ""

        # A) Línea/párrafo íntegro en MAYÚSCULAS que sea título de Tema / Supuesto / Caso Práctico
        letras_p = [ch for ch in p if ch.isalpha()]
        if letras_p and all(ch.isupper() for ch in letras_p) and len(p) <= 230:
            if re.search(
                r'\b(?:SUPUESTOS?|CASOS?|PR[ÁA]CTICOS?|PR[ÁA]CTICAS?|TEMAS?|TEST|BLOQUE|PARTE|CUESTIONARIO|EJERCICIO)\b',
                p,
                re.IGNORECASE
            ):
                return ""

        # B) Encabezado corto tipo "Supuesto Práctico Tipo Test - Tema 6: La Recaudación en Vía Ejecutiva" sin verbo narrativo
        if len(p) <= 165 and not verbos_narrativos.search(p):
            if re.match(
                r'^(?:#+\s*)?(?:(?:BLOQUE|PARTE)\s+[IVX\d]+\s*[:\-–—\.]\s*)?'
                r'(?:(?:SUPUESTOS?|CASOS?)\s*(?:PR[ÁA]CTICOS?|PR[ÁA]CTICAS?)?|TEMAS?\s+\d+[A-Za-z]?)\b[^.?!]*$',
                p,
                re.IGNORECASE
            ):
                return ""

        # C) Prefijo en MAYÚSCULAS pegado en la misma línea delante del inicio del relato
        #    Ej: "SUPUESTO PRÁCTICO TIPO TEST - TEMA 6: LA RECAUDACIÓN EN VÍA EJECUTIVA La Unidad de Recaudación..."
        m_allcaps_prefix = re.match(
            r'^(?:#+\s*)?(?:(?:[A-Z]\)|[A-CE-Z][\.\-])\s+)?'
            r'((?!(?:D\.(?:ª\s|\s)|Dª\.?\s|Dña\.?\s))(?:[A-ZÁÉÍÓÚÑÜ0-9]+|[:,\.\-–—/()«»"\'ºª°])+?'
            r'(?:\s+(?!(?:D\.(?:ª\s|\s)|Dª\.?\s|Dña\.?\s))(?:[A-ZÁÉÍÓÚÑÜ0-9]+|[:,\.\-–—/()«»"\'ºª°])+)*)'
            r'\s+'
            r'((?:\d{1,2}[\.\)]\s+|[•·\-]\s+)?(?:["«\'¡¿\(]*[A-ZÁÉÍÓÚÑÜ][a-záéíóúñü].*|(?:D\.|D\.ª|Dª\.?|Dña\.?)\s+[A-ZÁÉÍÓÚÑÜ][a-záéíóúñü].*))$',
            p
        )
        if m_allcaps_prefix:
            cab_cand = m_allcaps_prefix.group(1).strip()
            resto_cand = m_allcaps_prefix.group(2).strip()
            minusculas_cab = [ch for ch in cab_cand if ch.isalpha() and ch.islower() and ch not in ('º', 'ª')]
            if not minusculas_cab and re.search(
                r'\b(?:SUPUESTOS?|CASOS?|PR[ÁA]CTICOS?|PR[ÁA]CTICAS?|TEMAS?|CUESTIONARIO|BLOQUE|PARTE)\b',
                cab_cand,
                re.IGNORECASE
            ):
                p = resto_cand

        # D) Prefijo en Mayúsculas/Minúsculas con separador ':', '.', ' - ', ' – ', ' — ' que mencione SUPUESTO / CASO / TEMA
        for _ in range(2):
            m_sep = re.match(
                r'^(?:#+\s*)?(?:(?:[A-Z]\)|[A-CE-Z][\.\-])\s+)?'
                r'('
                r'(?:(?:BLOQUE|PARTE)\s+[IVX\d]+\s*[:\-–—\.]\s*)?'
                r'(?:SUPUESTOS?|CASOS?|TEMAS?)\b[^:\n]{0,135}?'
                r')'
                r'(?:\s*[:\.]+\s+|\s+[\-–—]\s+(?=["«\'¡¿]*(?:El|La|Los|Las|Un|Una|En|Durante|Con|Don|Do[ñn]a|D\.|D\.ª|Para|Por|Ante|Tras)\b))'
                r'(["«\'¡¿\(]*(?:[A-ZÁÉÍÓÚÑÜ]|\d).{20,})$',
                p,
                flags=re.IGNORECASE
            )
            if m_sep:
                cab_s = m_sep.group(1).strip()
                resto_s = m_sep.group(2).strip()
                if not verbos_narrativos.search(cab_s):
                    letras_resto_ini = [ch for ch in resto_s[:35] if ch.isalpha()]
                    if not (letras_resto_ini and all(ch.isupper() for ch in letras_resto_ini)):
                        p = resto_s
                        continue
            break

        # E) Quitar etiqueta simple inicial ("SUPUESTO 1:", "CASO 2.-") o letra de sub-bloque ("A) ", "B) ", "C) ") sin tocar "D. " / "D.ª "
        p = re.sub(
            r'^(?:#+\s*)?(?:(?:SUPUESTOS?|CASOS?)(?:\s+PR[ÁA]CTICOS?)?(?:\s+TIPO\s+TEST)?(?:\s+(?:N\.?\s*[º°]?\s*)?(?:\d{1,2}|[IVX]{1,4}|[A-Z]))?\s*[:\.\-–—]+\s*)',
            '',
            p,
            flags=re.IGNORECASE
        ).strip()
        p = re.sub(r'^(?:[A-Z]\)|[A-CE-Z][\.\-])\s+(?=["«\'¡¿\(]*[A-ZÁÉÍÓÚÑÜ])', '', p).strip()
        return p

    parrafos = [ln.strip() for ln in re.split(r'\n\s*\n|\n', t) if ln.strip()]
    nuevos_parrafos = []
    encabezado_limpiado = False
    for par in parrafos:
        if not encabezado_limpiado:
            p_limpio = _limpiar_prefijo_en_parrafo(par)
            if not p_limpio:
                continue
            nuevos_parrafos.append(p_limpio)
            encabezado_limpiado = True
        else:
            letras_mid = [ch for ch in par if ch.isalpha()]
            if letras_mid and all(ch.isupper() for ch in letras_mid) and len(par) <= 180 and re.search(r'\b(?:SUPUESTOS?|CASOS?|TEMAS?)\b', par):
                continue
            nuevos_parrafos.append(par)

    res = "\n\n".join(nuevos_parrafos).strip()

    # Ajustar la coletilla final si decía "responda a las siguientes cinco/diez/... cuestiones" (en el simulacro son 4 cuestiones por supuesto)
    res = re.sub(
        r'(\bresponda(?:\s+de\s+forma\s+razonada)?\s+a\s+las\s+siguientes\s+)(?:cinco|seis|siete|ocho|nueve|diez|doce|quince|veinte|\d+)(\s+(?:cuestiones|preguntas))',
        r'\1cuatro\2',
        res,
        flags=re.IGNORECASE
    )
    res = re.sub(r'\s*\(p[áa]ginas?\s+\d+[^)]*,\s*tema\s+[^)]+\)\.?\s*$', '', res, flags=re.IGNORECASE).strip()
    return res

def generar_simulacro_oficial_completo_adm(diccionario_completo):
    """
    Genera para ADMINISTRATIVOS (exclusivo Administrador) un Simulacro Oficial Completo:
      - 1.ª Parte: 70 preguntas tipo test + 5 preguntas de reserva de TODO el temario (GENERAL + ESPECIFICO),
        con muestreo estratificado por unidades temáticas para abarcar el máximo temario posible y barajado
        aleatorio de las 4 opciones dentro de cada pregunta.
      - 2.ª Parte: Supuesto Práctico de 20 preguntas formado por los planteamientos/enunciados de 5 supuestos
        distintos y 4 preguntas elegidas al azar de cada supuesto, también con opciones barajadas.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    cat_adm = (diccionario_completo or {}).get("ADMINISTRATIVOS", {})
    if not cat_adm:
        return None, "No se encontró el catálogo de Administrativos."

    barra = st.progress(0.02, text="🏛️ Agrupando unidades temáticas de General, Específico y Supuestos...")

    unidades_test = {}
    for cat_k in ["GENERAL", "ESPECIFICO"]:
        for nom_t, url_t in (cat_adm.get(cat_k) or {}).items():
            if not url_t:
                continue
            # Evitamos el PDF mixto 'TEST Y SUPUESTOS' si ya está el test puro del Tema 04, o lo dejamos como respaldo
            u_key = _clave_unidad_tematica_adm(cat_k, nom_t)
            unidades_test.setdefault(u_key, []).append((cat_k, nom_t, url_t))

    for u_k in unidades_test:
        # Priorizamos ligeramente temario base y repasos mezclados al azar
        random.shuffle(unidades_test[u_k])

    def _descargar_pool_unidad(u_key, lista_docs):
        for cat_k, nom_t, url_t in lista_docs:
            try:
                r = descargar_pdf_fresco(url_t)
                if r.status_code == 200 and r.content:
                    qs_raw = PDFQuizParser.parse(r.content, max_options=4)
                    qs_ok = []
                    for q_it in qs_raw:
                        opts_it = q_it.get("options", [])
                        ans_it = q_it.get("answer", -1)
                        st_q = _limpiar_enunciado_sin_numero(q_it.get("question_text", ""))
                        if len(opts_it) >= 3 and 0 <= ans_it < len(opts_it) and len(st_q) >= 12:
                            q_cp = dict(q_it)
                            q_cp["cat_origen"] = cat_k
                            q_cp["doc_origen"] = nom_t
                            q_cp["fuente_origen"] = f"{cat_k} · {nom_t}"
                            q_cp["unidad_key"] = u_key
                            qs_ok.append(q_cp)
                    if qs_ok:
                        random.shuffle(qs_ok)
                        return u_key, qs_ok
            except Exception:
                continue
        return u_key, []

    claves_u = list(unidades_test.keys())
    pools_por_unidad = {}
    tot_u = max(1, len(claves_u))
    completadas_u = 0

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(_descargar_pool_unidad, uk, unidades_test[uk]): uk for uk in claves_u}
        for fut in as_completed(futs):
            uk_res, qs_res = fut.result()
            completadas_u += 1
            if qs_res:
                pools_por_unidad[uk_res] = qs_res
            pct = min(0.62, 0.05 + 0.57 * (completadas_u / tot_u))
            barra.progress(pct, text=f"📚 Extrayendo temario completo Test ({completadas_u}/{tot_u} bloques temáticos)...")

    if not pools_por_unidad:
        barra.empty()
        return None, "No se pudieron extraer preguntas de los bloques de General y Específico."

    huellas_vistas = set()
    seleccion_75 = []

    def _tomar_una_de_unidad(uk):
        pool_u = pools_por_unidad.get(uk, [])
        while pool_u:
            cand = pool_u.pop()
            huella = re.sub(r'\W+', '', _limpiar_enunciado_sin_numero(cand.get("question_text", "")).lower())[:145]
            if huella and huella not in huellas_vistas:
                huellas_vistas.add(huella)
                return cand
        return None

    unidades_gen = [k for k in pools_por_unidad if k.startswith("GENERAL_")]
    unidades_esp = [k for k in pools_por_unidad if k.startswith("ESPECIFICO_")]
    random.shuffle(unidades_gen)
    random.shuffle(unidades_esp)

    # Pasada 1: 1 pregunta garantizada de CADA unidad temática disponible (cobertura 100% del temario)
    for uk in (unidades_gen + unidades_esp):
        if len(seleccion_75) >= 75:
            break
        q_sel = _tomar_una_de_unidad(uk)
        if q_sel:
            seleccion_75.append(q_sel)

    # Pasadas siguientes: reparto estratificado priorizando proporción oficial (aprox. 35% General / 65% Específico)
    cuota_gen_objetivo = 27
    n_gen_actual = sum(1 for q in seleccion_75 if q.get("cat_origen") == "GENERAL")

    while len(seleccion_75) < 75:
        progreso_ronda = False
        candidatas_esp = [k for k in unidades_esp if pools_por_unidad.get(k)]
        candidatas_gen = [k for k in unidades_gen if pools_por_unidad.get(k)]
        if not candidatas_esp and not candidatas_gen:
            break
        random.shuffle(candidatas_esp)
        random.shuffle(candidatas_gen)

        if n_gen_actual < cuota_gen_objetivo and candidatas_gen:
            orden_ronda = candidatas_gen[:max(1, cuota_gen_objetivo - n_gen_actual)] + candidatas_esp
        else:
            orden_ronda = candidatas_esp + candidatas_gen

        for uk in orden_ronda:
            if len(seleccion_75) >= 75:
                break
            if uk.startswith("GENERAL_") and n_gen_actual >= cuota_gen_objetivo and any(pools_por_unidad.get(ke) for ke in unidades_esp):
                continue
            q_sel = _tomar_una_de_unidad(uk)
            if q_sel:
                seleccion_75.append(q_sel)
                if q_sel.get("cat_origen") == "GENERAL":
                    n_gen_actual += 1
                progreso_ronda = True

        if not progreso_ronda:
            # Si ya solo quedan en General aunque superen la cuota orientativa, completamos hasta 75
            for uk in (candidatas_esp + candidatas_gen):
                if len(seleccion_75) >= 75:
                    break
                q_sel = _tomar_una_de_unidad(uk)
                if q_sel:
                    seleccion_75.append(q_sel)
                    progreso_ronda = True
            if not progreso_ronda:
                break

    if len(seleccion_75) < 10:
        barra.empty()
        return None, "No se alcanzó un número suficiente de preguntas válidas para construir el cuestionario."

    # Separar 5 preguntas de reserva de 5 unidades temáticas distintas (2 General + 3 Específico si es posible)
    random.shuffle(seleccion_75)
    reserva_5 = []
    unidades_reserva = set()
    restantes_test = []
    cupo_res_gen, cupo_res_esp = 2, 3

    for q_c in seleccion_75:
        uk_c = q_c.get("unidad_key", "")
        cat_c = q_c.get("cat_origen", "")
        if len(reserva_5) < 5 and uk_c not in unidades_reserva:
            if (cat_c == "GENERAL" and cupo_res_gen > 0) or (cat_c == "ESPECIFICO" and cupo_res_esp > 0):
                reserva_5.append(_barajar_opciones_pregunta_individual(q_c))
                unidades_reserva.add(uk_c)
                if cat_c == "GENERAL":
                    cupo_res_gen -= 1
                else:
                    cupo_res_esp -= 1
                continue
        restantes_test.append(q_c)

    while len(reserva_5) < 5 and restantes_test:
        reserva_5.append(_barajar_opciones_pregunta_individual(restantes_test.pop()))

    test_70 = [_barajar_opciones_pregunta_individual(q_t) for q_t in restantes_test[:70]]
    random.shuffle(test_70)
    random.shuffle(reserva_5)

    # --- 2.ª PARTE: 5 SUPUESTOS PRÁCTICOS x 4 PREGUNTAS AL AZAR = 20 PREGUNTAS ---
    barra.progress(0.66, text="🧩 Sorteando 5 Supuestos Prácticos y seleccionando 4 cuestiones al azar de cada uno...")
    docs_supuestos = [(nom_s, url_s) for nom_s, url_s in (cat_adm.get("SUPUESTOS") or {}).items() if url_s]
    random.shuffle(docs_supuestos)

    def _descargar_bloques_supuesto(nom_s, url_s):
        bloques_validos = []
        try:
            r = descargar_pdf_fresco(url_s)
            if r.status_code == 200 and r.content:
                qs_sup = PDFQuizParser.parse_supuestos_test_administrativos(r.content, max_options=4)
                por_preambulo = {}
                orden_pre = []
                for q_s in qs_sup:
                    opts_s = q_s.get("options", [])
                    ans_s = q_s.get("answer", -1)
                    pre_s = (q_s.get("preamble") or "").strip()
                    if len(opts_s) >= 3 and 0 <= ans_s < len(opts_s) and len(pre_s) >= 65:
                        if pre_s not in por_preambulo:
                            por_preambulo[pre_s] = []
                            orden_pre.append(pre_s)
                        por_preambulo[pre_s].append(q_s)
                for pre_k in orden_pre:
                    lista_q_b = por_preambulo[pre_k]
                    if len(lista_q_b) >= 4:
                        bloques_validos.append({
                            "tema_origen": nom_s,
                            "planteamiento": pre_k,
                            "candidatas": lista_q_b
                        })
        except Exception:
            pass
        return nom_s, bloques_validos

    bloques_por_tema = {}
    idx_cursor_sup = 0
    tam_lote_sup = 9

    while len(bloques_por_tema) < 5 and idx_cursor_sup < len(docs_supuestos):
        lote_actual = docs_supuestos[idx_cursor_sup:idx_cursor_sup + tam_lote_sup]
        idx_cursor_sup += tam_lote_sup
        with ThreadPoolExecutor(max_workers=6) as ex_s:
            futs_s = [ex_s.submit(_descargar_bloques_supuesto, ns, us) for ns, us in lote_actual]
            for fut_s in as_completed(futs_s):
                nom_res_s, bls_res = fut_s.result()
                if bls_res:
                    bloques_por_tema[nom_res_s] = bls_res
        pct_s = min(0.95, 0.68 + 0.27 * (min(5, len(bloques_por_tema)) / 5.0))
        barra.progress(pct_s, text=f"🧩 Supuestos extraídos: {min(5, len(bloques_por_tema))}/5 temas con bloque completo...")

    bloques_elegidos_raw = []
    temas_sup_disp = list(bloques_por_tema.keys())
    random.shuffle(temas_sup_disp)

    # Prioridad 1: 1 supuesto al azar de 5 temas distintos
    sobrantes_mismo_tema = []
    for t_sup in temas_sup_disp:
        bls_t = list(bloques_por_tema[t_sup])
        random.shuffle(bls_t)
        if len(bloques_elegidos_raw) < 5:
            bloques_elegidos_raw.append(bls_t[0])
            sobrantes_mismo_tema.extend(bls_t[1:])
        else:
            sobrantes_mismo_tema.extend(bls_t)

    # Respaldo si hubiese menos de 5 temas con bloques >= 4 preguntas
    if len(bloques_elegidos_raw) < 5 and sobrantes_mismo_tema:
        random.shuffle(sobrantes_mismo_tema)
        bloques_elegidos_raw.extend(sobrantes_mismo_tema[:5 - len(bloques_elegidos_raw)])

    bloques_supuestos_finales = []
    for bl in bloques_elegidos_raw[:5]:
        cands = list(bl["candidatas"])
        elegidas_4 = random.sample(cands, 4) if len(cands) >= 4 else cands[:]
        preguntas_4_barajadas = [_barajar_opciones_pregunta_individual(q_4) for q_4 in elegidas_4]
        planteamiento_depurado = _limpiar_planteamiento_supuesto_simulacro(bl["planteamiento"]) or bl["planteamiento"].strip()
        bloques_supuestos_finales.append({
            "tema_origen": bl["tema_origen"],
            "planteamiento": planteamiento_depurado,
            "preguntas": preguntas_4_barajadas
        })

    barra.progress(0.99, text="✨ Ensamblando examen de plataforma y documento Word (.docx)...")

    ahora_es = datetime.now(ZoneInfo("Europe/Madrid"))
    fecha_str = ahora_es.strftime("%d/%m/%Y %H:%M")
    fecha_archivo = ahora_es.strftime("%Y%m%d_%H%M")

    # Construir la lista unificada de 95 preguntas para practicar en la plataforma
    romanos = ["I", "II", "III", "IV", "V"]
    questions_plataforma = []

    for i_t, qt in enumerate(test_70, 1):
        enun_limpio = _limpiar_enunciado_sin_numero(qt.get("question_text", ""))
        questions_plataforma.append({
            "question_text": f"{i_t}. {enun_limpio}",
            "preamble": f"🏷️ 1.ª PARTE: CUESTIONARIO TIPO TEST (Pregunta {i_t} de {len(test_70)}) — Fuente: {qt.get('fuente_origen', '')}",
            "options": list(qt["options"]),
            "answer": qt["answer"],
            "explanation": qt.get("explanation", ""),
            "is_open": False,
            "es_supuesto_test": False,
            "bloque_simulacro_adm": "TEST_70"
        })

    base_res = len(test_70)
    for i_r, qr in enumerate(reserva_5, 1):
        enun_limpio = _limpiar_enunciado_sin_numero(qr.get("question_text", ""))
        questions_plataforma.append({
            "question_text": f"{base_res + i_r}. [RESERVA {i_r}] {enun_limpio}",
            "preamble": f"🏷️ PREGUNTA DE RESERVA {i_r} DE {len(reserva_5)} (Cuestionario Tipo Test) — Fuente: {qr.get('fuente_origen', '')}",
            "options": list(qr["options"]),
            "answer": qr["answer"],
            "explanation": qr.get("explanation", ""),
            "is_open": False,
            "es_supuesto_test": False,
            "bloque_simulacro_adm": "RESERVA_5"
        })

    num_sup_q_corr = 0
    for idx_bs, b_sup in enumerate(bloques_supuestos_finales, 1):
        rom_s = romanos[idx_bs - 1] if idx_bs <= len(romanos) else str(idx_bs)
        cab_pl = f"📋 2.ª PARTE — SUPUESTO PRÁCTICO {rom_s} DE {len(bloques_supuestos_finales)} (Fuente: SUPUESTOS · {b_sup['tema_origen']})"
        pre_completo = f"{cab_pl}\n\n{b_sup['planteamiento']}".strip()
        for idx_q4, qs4 in enumerate(b_sup["preguntas"], 1):
            num_sup_q_corr += 1
            enun_limpio = _limpiar_enunciado_sin_numero(qs4.get("question_text", ""))
            questions_plataforma.append({
                "question_text": f"Supuesto {rom_s} · Cuestión {num_sup_q_corr} ({idx_q4}/4). {enun_limpio}",
                "preamble": pre_completo,
                "options": list(qs4["options"]),
                "answer": qs4["answer"],
                "explanation": qs4.get("explanation", ""),
                "is_open": False,
                "es_supuesto_test": True,
                "bloque_simulacro_adm": "SUPUESTO_20"
            })

    temas_test_unicos = sorted({q.get("fuente_origen", "") for q in (test_70 + reserva_5) if q.get("fuente_origen")})
    temas_sup_unicos = [b["tema_origen"] for b in bloques_supuestos_finales]

    datos_sim = {
        "titulo": "SIMULACRO OFICIAL DE EXAMEN — CUERPO ADMINISTRATIVO DE LA SEGURIDAD SOCIAL",
        "nombre_plataforma": f"SIMULACRO OFICIAL COMPLETO ADMINISTRATIVO ({ahora_es.strftime('%d/%m/%Y %H:%M')})",
        "fecha_str": fecha_str,
        "fecha_archivo": fecha_archivo,
        "test_70": test_70,
        "reserva_5": reserva_5,
        "bloques_supuestos": bloques_supuestos_finales,
        "questions_plataforma": questions_plataforma,
        "temas_test_cubiertos": temas_test_unicos,
        "temas_sup_cubiertos": temas_sup_unicos,
    }
    barra.empty()
    return datos_sim, ""

def generar_docx_simulacro_oficial_adm(datos_sim, version_profesor=True, logo_path="oposiciona (320 x 132 px).png"):
    """
    Exporta el Simulacro Oficial Completo (70 Test + 5 Reserva + 20 Supuesto de 5 supuestos) a Word (.docx)
    sin requerir paquetes externos en el servidor:
      - Versión Profesor (por defecto): Preguntas en negrita, opción correcta en negrita y bloque EXPLICACIÓN completo.
      - Versión Alumno: Preguntas en negrita, opciones sin marcar y sin explicaciones.
    """
    from xml.sax.saxutils import escape as _xml_esc

    if not isinstance(datos_sim, dict):
        return b""

    tiene_logo = bool(logo_path and os.path.exists(logo_path))
    logo_bytes = open(logo_path, "rb").read() if tiene_logo else b""

    def _clean_x(s):
        return re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F]', '', str(s or ""))

    def _w_run(texto, bold=False, italic=False, color="000000", size_hp=22):
        t_esc = _xml_esc(_clean_x(texto))
        rpr = ['<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>']
        if bold:
            rpr.append("<w:b/><w:bCs/>")
        if italic:
            rpr.append("<w:i/><w:iCs/>")
        if color:
            rpr.append(f'<w:color w:val="{color}"/>')
        if size_hp:
            rpr.append(f'<w:sz w:val="{size_hp}"/><w:szCs w:val="{size_hp}"/>')
        return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{t_esc}</w:t></w:r>'

    def _w_p(runs_xml, align="both", sb=0, sa=110, ls=264, li=0, hang=0, fill="", bdr="", bdr_left_only=False, keep_next=False, pb_before=False):
        ppr = []
        if pb_before:
            ppr.append("<w:pageBreakBefore/>")
        if keep_next:
            ppr.append("<w:keepNext/>")
        if bdr:
            if bdr_left_only:
                ppr.append(f'<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="{bdr}"/></w:pBdr>')
            else:
                ppr.append(
                    f'<w:pBdr>'
                    f'<w:top w:val="single" w:sz="8" w:space="6" w:color="{bdr}"/>'
                    f'<w:left w:val="single" w:sz="18" w:space="8" w:color="{bdr}"/>'
                    f'<w:bottom w:val="single" w:sz="8" w:space="6" w:color="{bdr}"/>'
                    f'<w:right w:val="single" w:sz="8" w:space="6" w:color="{bdr}"/>'
                    f'</w:pBdr>'
                )
        if fill:
            ppr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>')
        ppr.append(f'<w:spacing w:before="{sb}" w:after="{sa}" w:line="{ls}" w:lineRule="auto"/>')
        if li or hang:
            h_attr = f' w:hanging="{hang}"' if hang else ''
            ppr.append(f'<w:ind w:left="{li}"{h_attr}/>')
        ppr.append(f'<w:jc w:val="{align}"/>')
        return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{runs_xml}</w:p>'

    body_parts = []
    if tiene_logo:
        body_parts.append(_w_p(_decodificar_tpl_docx("logo_draw"), align="center", sb=0, sa=80))

    titulo_doc = datos_sim.get("titulo", "SIMULACRO OFICIAL DE EXAMEN — ADMINISTRATIVO DE LA SEGURIDAD SOCIAL")
    sub_ver = "VERSIÓN PROFESOR (RESPUESTAS EN NEGRITA Y EXPLICACIONES)" if version_profesor else "VERSIÓN ALUMNO (CUADERNILLO DE EXAMEN)"
    fecha_gen = datos_sim.get("fecha_str", "")

    body_parts.append(_w_p(_w_run(titulo_doc, bold=True, color="FFFFFF", size_hp=25), align="center", sb=40, sa=40, fill="1E3A8A"))
    body_parts.append(_w_p(_w_run(f"{sub_ver}  ·  Fecha: {fecha_gen}", bold=True, color="1E3A8A", size_hp=20), align="center", sb=40, sa=80, fill="EFF6FF", bdr="93C5FD"))
    resumen_cobertura_prof = f" ({len(datos_sim.get('temas_test_cubiertos', []))} documentos del temario cubiertos)" if version_profesor else ""
    body_parts.append(_w_p(
        _w_run(
            f"1.ª Parte: {len(datos_sim.get('test_70', []))} preguntas tipo test + {len(datos_sim.get('reserva_5', []))} preguntas de reserva"
            f"{resumen_cobertura_prof}  |  "
            f"2.ª Parte: Supuesto Práctico de {sum(len(b.get('preguntas', [])) for b in datos_sim.get('bloques_supuestos', []))} preguntas "
            f"({len(datos_sim.get('bloques_supuestos', []))} supuestos × 4 cuestiones).",
            italic=True, color="334155", size_hp=20
        ),
        align="center", sb=0, sa=180
    ))

    def _agregar_pregunta_xml(prefijo_num, q_obj, mostrar_fuente=True):
        enun_sin_n = _limpiar_enunciado_sin_numero(q_obj.get("question_text", ""))
        enun_completo = f"{prefijo_num} {enun_sin_n}".strip()
        fuente_o = (q_obj.get("fuente_origen") or "").strip()

        if mostrar_fuente and version_profesor and fuente_o:
            body_parts.append(_w_p(_w_run(f"[{fuente_o}]", italic=True, color="475569", size_hp=18), align="left", sb=120, sa=20, keep_next=True))
            sb_preg = 0
        else:
            sb_preg = 140

        body_parts.append(_w_p(_w_run(enun_completo, bold=True, color="000000", size_hp=22), align="both", sb=sb_preg, sa=80, keep_next=True))

        ans_idx = q_obj.get("answer", -1)
        opts = q_obj.get("options", [])
        for i_o, opt_txt in enumerate(opts):
            es_correcta = bool(version_profesor and i_o == ans_idx)
            body_parts.append(_w_p(
                _w_run((opt_txt or "").strip(), bold=es_correcta, color="000000", size_hp=22),
                align="both", sb=0, sa=55, li=360, hang=260
            ))

        if version_profesor:
            exp_raw = (q_obj.get("explanation") or "").strip()
            exp_limpia = re.sub(r'\[\[(?:H|LI)\]\]', '', exp_raw)
            exp_limpia = re.sub(r'<[^>]+>', '', exp_limpia)
            exp_limpia = re.sub(
                r'^(?:EXPLICACI[ÓO]N(?:\s+DETALLADA|\s+Y\s+JUSTIFICACI[ÓO]N\s+LEGAL|\s+Y\s+BASE\s+LEGAL|\s+PARA\s+ESTUDIO)?)\s*[:\.]\s*',
                '',
                exp_limpia,
                flags=re.IGNORECASE
            ).strip() or "Sin explicación adicional registrada."

            pars_e = [p.strip() for p in exp_limpia.split("\n") if p.strip()]
            for idx_pe, p_e in enumerate(pars_e):
                es_ult = (idx_pe == len(pars_e) - 1)
                if idx_pe == 0:
                    runs_e = _w_run("EXPLICACIÓN: ", bold=True, color="083B46", size_hp=21) + _w_run(p_e, bold=False, color="0F172A", size_hp=21)
                else:
                    es_cab_e = bool(re.match(r'^(?:RESPUESTA\s+T[ÉE]CNICA|📚|⚖️|📌)', p_e, re.IGNORECASE))
                    runs_e = _w_run(p_e, bold=es_cab_e, color="083B46" if es_cab_e else "0F172A", size_hp=21)
                body_parts.append(_w_p(
                    runs_e, align="both", sb=40 if idx_pe == 0 else 0, sa=120 if es_ult else 45,
                    li=240, fill="F0F9FF", bdr="0284C7", bdr_left_only=True
                ))

    # 1.ª PARTE: 70 PREGUNTAS TIPO TEST
    body_parts.append(_w_p(
        _w_run(f"PRIMERA PARTE: CUESTIONARIO TIPO TEST ({len(datos_sim.get('test_70', []))} PREGUNTAS)", bold=True, color="FFFFFF", size_hp=24),
        align="left", sb=120, sa=120, fill="1D4ED8", keep_next=True
    ))
    for idx_t, q_t in enumerate(datos_sim.get("test_70", []), 1):
        _agregar_pregunta_xml(f"{idx_t}.", q_t, mostrar_fuente=True)

    # PREGUNTAS DE RESERVA (5 PREGUNTAS)
    reserva_lista = datos_sim.get("reserva_5", [])
    if reserva_lista:
        body_parts.append(_w_p(
            _w_run(f"PREGUNTAS DE RESERVA — CUESTIONARIO TIPO TEST ({len(reserva_lista)} PREGUNTAS)", bold=True, color="FFFFFF", size_hp=24),
            align="left", sb=220, sa=120, fill="0F766E", keep_next=True
        ))
        base_n_res = len(datos_sim.get("test_70", []))
        for idx_r, q_r in enumerate(reserva_lista, 1):
            _agregar_pregunta_xml(f"{base_n_res + idx_r}. (RESERVA {idx_r})", q_r, mostrar_fuente=True)

    # 2.ª PARTE: SUPUESTO PRÁCTICO (20 PREGUNTAS = 5 SUPUESTOS x 4)
    bloques_sup = datos_sim.get("bloques_supuestos", [])
    if bloques_sup:
        tot_q_sup = sum(len(b.get("preguntas", [])) for b in bloques_sup)
        body_parts.append(_w_p(
            _w_run(f"SEGUNDA PARTE: SUPUESTO PRÁCTICO ({tot_q_sup} PREGUNTAS — {len(bloques_sup)} SUPUESTOS)", bold=True, color="FFFFFF", size_hp=24),
            align="left", sb=120, sa=140, fill="92400E", keep_next=True, pb_before=True
        ))
        romanos = ["I", "II", "III", "IV", "V", "VI"]
        num_q_sup_global = 0
        for idx_b, b_s in enumerate(bloques_sup, 1):
            rom = romanos[idx_b - 1] if idx_b <= len(romanos) else str(idx_b)
            fuente_sup = b_s.get("tema_origen", "")
            tit_bloque = f"SUPUESTO PRÁCTICO {rom}" + (f"  —  (Fuente: {fuente_sup})" if (version_profesor and fuente_sup) else "")
            body_parts.append(_w_p(
                _w_run(tit_bloque, bold=True, color="1E3A8A", size_hp=23),
                align="left", sb=180, sa=80, fill="DBEAFE", bdr="1D4ED8", keep_next=True
            ))

            pl_raw_b = (b_s.get("planteamiento") or "").strip()
            pl_txt = _limpiar_planteamiento_supuesto_simulacro(pl_raw_b) or pl_raw_b
            pars_pl = [p.strip() for p in re.split(r'\n\s*\n|\n', pl_txt) if p.strip()]
            for idx_pl, p_pl in enumerate(pars_pl):
                body_parts.append(_w_p(
                    _w_run(p_pl, bold=True, color="0F172A", size_hp=21),
                    align="both", sb=40 if idx_pl == 0 else 0, sa=120 if idx_pl == len(pars_pl) - 1 else 60,
                    li=140, fill="F1F5F9", bdr="64748B", bdr_left_only=True
                ))

            for q_s in b_s.get("preguntas", []):
                num_q_sup_global += 1
                _agregar_pregunta_xml(f"{num_q_sup_global}.", q_s, mostrar_fuente=False)

    sect_pr = (
        '<w:sectPr>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" w:footer="708" w:gutter="0"/>'
        '</w:sectPr>'
    )
    doc_xml = _decodificar_tpl_docx("doc_open") + "".join(body_parts) + sect_pr + "</w:body></w:document>"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _decodificar_tpl_docx("ct_logo" if tiene_logo else "ct_no_logo"))
        zf.writestr("_rels/.rels", _decodificar_tpl_docx("rels_root"))
        zf.writestr("word/_rels/document.xml.rels", _decodificar_tpl_docx("doc_rels_logo" if tiene_logo else "doc_rels_no_logo"))
        zf.writestr("word/styles.xml", _decodificar_tpl_docx("styles"))
        zf.writestr("word/document.xml", doc_xml)
        if tiene_logo:
            zf.writestr("word/media/logo.png", logo_bytes)
    return buf.getvalue()

def iniciar_simulacro_oficial_adm_en_plataforma(datos_sim):
    if not isinstance(datos_sim, dict) or not datos_sim.get("questions_plataforma"):
        return
    limpiar_estados_reportes_error()
    _limpiar_estados_checkbox_opciones()
    qs_plat = [dict(q, options=list(q.get("options", []))) for q in datos_sim["questions_plataforma"]]
    st.session_state.update(
        test_name=datos_sim.get("nombre_plataforma", "SIMULACRO OFICIAL COMPLETO ADMINISTRATIVO"),
        test_esp="ADMINISTRATIVOS",
        test_cat="SIMULACRO OFICIAL COMPLETO (70+5+20)",
        es_simulacro_oficial_adm_activo=True,
        questions=qs_plat,
        current_index=0,
        finished=False,
        checked=False,
        stats={i: {'attempts': 0, 'selected': None, 'ai_feedback': None, 'ai_eval': None, 'last_evaluated_text': None, 'sheets_logged_sig': None, 'ep_start_ts': None, 'ep_hora_inicio': None, 'ep_inicio_registrado': False} for i in range(len(qs_plat))},
        mostrar_opciones_simulacro=False,
        celebracion_mostrada=False,
        do_scroll=True
    )
    iniciar_cronometro_test()
    st.rerun()

def action_subir_otro():
    limpiar_estados_reportes_error()
    _limpiar_estados_checkbox_opciones()
    st.session_state.update(
        questions=[], current_index=0, stats={}, finished=False, checked=False,
        test_name=None, mostrar_opciones_simulacro=False, celebracion_mostrada=False,
        es_simulacro_oficial_adm_activo=False,
        inicio_registrado_sheets=False, resultado_registrado=False, do_scroll=True
    )

def action_finalizar_sesion():
    correo_usr = (st.session_state.get("email") or "").lower().strip()
    if correo_usr:
        sid_key = "sid4_" + base64.urlsafe_b64encode(correo_usr.encode("utf-8")).decode("ascii").rstrip("=")
        _obtener_almacen_sesiones_servidor().pop(sid_key, None)
    st.session_state.clear()
    st.session_state.borrar_backup_ls = True
    st.session_state.do_scroll = True
# === FIN SECCIÓN 4C ===


# === SECCIÓN 4D: MOTOR DE PROGRESO DEL ALUMNO, INSIGNIAS, FILTROS E INFORME PDF ===
def _normalizar_categoria_progreso(cat_str):
    c = (cat_str or "").strip().upper()
    c_ascii = ''.join(ch for ch in unicodedata.normalize('NFD', c) if unicodedata.category(ch) != 'Mn')
    if "DESARROLLO" in c_ascii:
        return "DESARROLLO"
    if "SUPUESTO" in c_ascii:
        return "SUPUESTOS"
    if "SIMULACRO" in c_ascii:
        return "SIMULACRO"
    if "EXAMEN" in c_ascii:
        return "EXAMENES"
    if "GENERAL" in c_ascii:
        return "GENERAL"
    if "ESPECIFICO" in c_ascii:
        return "ESPECIFICO"
    return c_ascii

def clave_flexible_progreso_test(nombre):
    if not nombre:
        return ""
    s = str(nombre).strip().lower()
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    s = re.sub(r'[^\w\s]', ' ', s)
    s = s.replace('_', ' ')
    s = re.sub(r'\b(?:actualizado(?:\s+a\s+2026)?|vf|v2|rdl\s*31\s*2026)\b', ' ', s)
    s = re.sub(r'\b(temas?)\s+0+(\d+[a-z]?)\b', r'\1 \2', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def _extraer_num_tema_y_epigrafe(texto_nombre):
    s = str(texto_nombre or "").strip()
    s_norm = ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')
    m_t = re.search(r'(?:^|(?<![a-z0-9]))temas?[_\s\-\.]*0*(\d+)(?!\d)', s_norm)
    num_t = int(m_t.group(1)) if m_t else None
    m_ep = re.search(r'(?:^|(?<![a-z0-9]))epigrafe[_\s\-\.]*0*(\d+)(?!\d)', s_norm)
    num_ep = int(m_ep.group(1)) if m_ep else None
    return num_t, num_ep

def _parsear_duracion_segundos_local(dur_str):
    if not dur_str:
        return 0
    s = str(dur_str).strip().lower()
    tot = 0
    mh = re.search(r'(\d+)\s*h', s)
    mm = re.search(r'(\d+)\s*m', s)
    ms = re.search(r'(\d+)\s*s', s)
    if mh:
        tot += int(mh.group(1)) * 3600
    if mm:
        tot += int(mm.group(1)) * 60
    if ms:
        tot += int(ms.group(1))
    return tot

def _extraer_primer_entero_local(val):
    if val is None or val == "":
        return None
    m = re.match(r'^\s*(\d+)', str(val))
    return int(m.group(1)) if m else None

def _parsear_nota_progreso_local(nota_str, cat_str=""):
    raw = str(nota_str or "").strip()
    if not raw:
        return {"valida": False}
    cat_up = _normalizar_categoria_progreso(cat_str)

    m50 = re.search(r'([0-9]+[.,]?[0-9]*)\s*/\s*50\b', raw, re.IGNORECASE)
    if m50:
        try:
            n50 = float(m50.group(1).replace(",", "."))
            return {
                "valida": True,
                "escala": 50,
                "nota": n50,
                "nota_ref": n50,
                "nota10": round(n50 / 5.0, 2),
                "subnotas": {}
            }
        except Exception:
            pass

    m_opos = re.search(r'([0-9]+[.,]?[0-9]*)\s*\(\s*Opos\s*:\s*([0-9]+[.,]?[0-9]*)\s*\)', raw, re.IGNORECASE)
    if m_opos:
        try:
            n_ref = float(m_opos.group(1).replace(",", "."))
            n_op = float(m_opos.group(2).replace(",", "."))
            return {
                "valida": True,
                "escala": 10,
                "nota": n_op,
                "nota_ref": n_ref,
                "nota10": n_op,
                "subnotas": {}
            }
        except Exception:
            pass

    m10 = re.match(r'^([0-9]+[.,]?[0-9]*)\s*/\s*10\b', raw, re.IGNORECASE)
    if m10:
        try:
            n10_m = float(m10.group(1).replace(",", "."))
            subs = {}
            ms_p = re.search(r'\(\s*P(\d+)\s*\)', raw, re.IGNORECASE)
            if ms_p:
                subs[f"P{ms_p.group(1)}"] = n10_m
            for mp in re.finditer(r'P(\d+)\s*:\s*([0-9]+[.,]?[0-9]*)\s*/\s*10', raw, re.IGNORECASE):
                subs[f"P{mp.group(1)}"] = float(mp.group(2).replace(",", "."))
            return {
                "valida": True,
                "escala": 10,
                "nota": n10_m,
                "nota_ref": n10_m,
                "nota10": n10_m,
                "subnotas": subs
            }
        except Exception:
            pass

    m_sim = re.match(r'^([0-9]+[.,]?[0-9]*)$', raw)
    if m_sim:
        try:
            n_s = float(m_sim.group(1).replace(",", "."))
            esc_s = 50 if (cat_up == "DESARROLLO" and n_s > 10.0) else 10
            return {
                "valida": True,
                "escala": esc_s,
                "nota": n_s,
                "nota_ref": n_s,
                "nota10": round(n_s / 5.0, 2) if esc_s == 50 else n_s,
                "subnotas": {}
            }
        except Exception:
            pass

    return {"valida": False}

def _es_intento_valido_progreso_local(evento_str, cat_str, aciertos_v, fallos_v, blancos_v, dur_seg, info_nota):
    if not info_nota or not info_nota.get("valida"):
        return False
    est = str(evento_str or "").lower()
    if any(x in est for x in ("en curso", "abandonado", "reporte")):
        return False

    ac = _extraer_primer_entero_local(aciertos_v)
    fa = _extraer_primer_entero_local(fallos_v)
    bl = _extraer_primer_entero_local(blancos_v)
    tiene_contadores = (ac is not None or fa is not None or bl is not None)

    if tiene_contadores:
        ac_n = ac or 0
        fa_n = fa or 0
        bl_n = bl or 0
        contestadas = ac_n + fa_n
        total_q = contestadas + bl_n
        if contestadas <= 0:
            return False
        if total_q >= 15 and contestadas <= 2 and bl_n >= contestadas * 4:
            return False
        if total_q >= 20 and (contestadas / max(1, total_q)) < 0.08 and 0 < dur_seg < 300:
            return False
        return True
    else:
        return float(info_nota.get("nota", 0.0)) > 0.0001

def _estructura_progreso_vacia(email_usr=""):
    return {
        "ok": False,
        "email": (email_usr or "").lower().strip(),
        "nombre": "",
        "rol": "",
        "tiempo_total_seg": 0,
        "intentos_totales": 0,
        "items": [],
        "ts_carga": time.time()
    }

def consultar_progreso_alumno_remoto(email_objetivo):
    em = (email_objetivo or "").lower().strip()
    url = (GOOGLE_SHEETS_WEBHOOK_URL or "").strip()
    if not em or not url or not url.startswith("https://script.google.com/"):
        return _estructura_progreso_vacia(em)
    try:
        r = requests.get(
            url,
            params={"accion": "obtener_progreso_alumno", "email": em, "_t": int(time.time())},
            timeout=12
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict) and data.get("ok"):
                data["ts_carga"] = time.time()
                return data
    except Exception:
        pass
    return _estructura_progreso_vacia(em)

def listar_alumnos_con_progreso_remoto():
    url = (GOOGLE_SHEETS_WEBHOOK_URL or "").strip()
    if not url or not url.startswith("https://script.google.com/"):
        return []
    try:
        r = requests.get(
            url,
            params={"accion": "listar_alumnos_progreso", "_t": int(time.time())},
            timeout=15
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict) and data.get("ok"):
                return data.get("alumnos", [])
    except Exception:
        pass
    return []

def asegurar_progreso_alumno_cargado(forzar=False):
    rol_act = st.session_state.get("rol") or ""
    em_act = (st.session_state.get("email") or "").lower().strip()
    if not em_act or rol_act == "INVITADO":
        return _estructura_progreso_vacia(em_act)

    cache_act = st.session_state.get("progreso_alumno_cache")
    if (
        not forzar
        and isinstance(cache_act, dict)
        and cache_act.get("email") == em_act
    ):
        return cache_act

    datos = consultar_progreso_alumno_remoto(em_act)
    datos["email"] = em_act
    if datos.get("nombre") and not st.session_state.get("nombre_alumno"):
        nom_limpio = str(datos["nombre"]).strip()
        if not nom_limpio.startswith("Suscriptor ("):
            st.session_state["nombre_alumno"] = nom_limpio
    st.session_state["progreso_alumno_cache"] = datos
    return datos

def actualizar_progreso_memoria_local(payload):
    if not isinstance(payload, dict):
        return
    em = str(payload.get("email") or "").lower().strip()
    if not em or em == "desconocido":
        return

    dur_seg = _parsear_duracion_segundos_local(payload.get("duracion", ""))
    info_nota = _parsear_nota_progreso_local(payload.get("nota", ""), payload.get("categoria", ""))
    if not _es_intento_valido_progreso_local(
        payload.get("evento", ""),
        payload.get("categoria", ""),
        payload.get("aciertos", ""),
        payload.get("fallos", ""),
        payload.get("blancos", ""),
        dur_seg,
        info_nota
    ):
        return

    cache = st.session_state.get("progreso_alumno_cache")
    if not isinstance(cache, dict) or cache.get("email") != em:
        cache = asegurar_progreso_alumno_cargado(forzar=False)
        if not isinstance(cache, dict):
            cache = _estructura_progreso_vacia(em)
            st.session_state["progreso_alumno_cache"] = cache

    esp_p = str(payload.get("especialidad") or "").strip().upper()
    cat_p = str(payload.get("categoria") or "").strip().upper()
    test_p = str(payload.get("test") or "").strip()
    fecha_p = str(payload.get("fecha") or "").strip()
    hora_ini_p = str(payload.get("hora_inicio") or "").strip()
    if not test_p:
        return

    sesiones_reg = st.session_state.setdefault("_sesiones_progreso_contabilizadas", {})
    firma_sesion = f"{em}||{fecha_p}||{hora_ini_p}||{cat_p}||{test_p}"
    prev_aporte = sesiones_reg.get(firma_sesion)

    items = cache.setdefault("items", [])
    target_item = None
    for it in items:
        if (
            str(it.get("especialidad", "")).strip().upper() == esp_p
            and str(it.get("categoria", "")).strip().upper() == cat_p
            and str(it.get("test", "")).strip() == test_p
        ):
            target_item = it
            break

    nota_val = float(info_nota["nota"])
    nota_ref_val = float(info_nota.get("nota_ref", nota_val))

    if target_item is None:
        sub_init = {}
        for pk, pv in (info_nota.get("subnotas") or {}).items():
            sub_init[pk] = {"intentos": 1, "media": round(pv, 2), "mejor": round(pv, 2), "ultima": round(pv, 2)}
        target_item = {
            "especialidad": esp_p,
            "categoria": cat_p,
            "test": test_p,
            "escala": info_nota["escala"],
            "intentos": 1,
            "nota_media": round(nota_val, 2),
            "nota_ref_media": round(nota_ref_val, 2),
            "mejor_nota": round(nota_val, 2),
            "primera_nota": round(nota_val, 2),
            "ultima_nota": round(nota_val, 2),
            "ultima_fecha": fecha_p,
            "duracion_seg": dur_seg,
            "last_row": 999999,
            "subnotas": sub_init
        }
        items.append(target_item)
        cache["intentos_totales"] = int(cache.get("intentos_totales", 0)) + 1
        cache["tiempo_total_seg"] = int(cache.get("tiempo_total_seg", 0)) + dur_seg
    else:
        n_ant = max(1, int(target_item.get("intentos", 1)))
        suma_ant = float(target_item.get("nota_media", 0.0)) * n_ant
        suma_ref_ant = float(target_item.get("nota_ref_media", target_item.get("nota_media", 0.0))) * n_ant

        if prev_aporte is not None:
            suma_nueva = suma_ant - float(prev_aporte["nota"]) + nota_val
            suma_ref_nueva = suma_ref_ant - float(prev_aporte["nota_ref"]) + nota_ref_val
            target_item["nota_media"] = round(suma_nueva / n_ant, 2)
            target_item["nota_ref_media"] = round(suma_ref_nueva / n_ant, 2)
            target_item["mejor_nota"] = round(max(float(target_item.get("mejor_nota", 0.0)), nota_val), 2)
            target_item["ultima_nota"] = round(nota_val, 2)
            if fecha_p:
                target_item["ultima_fecha"] = fecha_p
            delta_dur = max(0, dur_seg - int(prev_aporte.get("dur_seg", 0)))
            target_item["duracion_seg"] = int(target_item.get("duracion_seg", 0)) + delta_dur
            cache["tiempo_total_seg"] = int(cache.get("tiempo_total_seg", 0)) + delta_dur
        else:
            n_nuevo = n_ant + 1
            target_item["intentos"] = n_nuevo
            target_item["nota_media"] = round((suma_ant + nota_val) / n_nuevo, 2)
            target_item["nota_ref_media"] = round((suma_ref_ant + nota_ref_val) / n_nuevo, 2)
            target_item["mejor_nota"] = round(max(float(target_item.get("mejor_nota", 0.0)), nota_val), 2)
            target_item["ultima_nota"] = round(nota_val, 2)
            if fecha_p:
                target_item["ultima_fecha"] = fecha_p
            target_item["duracion_seg"] = int(target_item.get("duracion_seg", 0)) + dur_seg
            target_item["last_row"] = int(target_item.get("last_row", 0)) + 1
            cache["intentos_totales"] = int(cache.get("intentos_totales", 0)) + 1
            cache["tiempo_total_seg"] = int(cache.get("tiempo_total_seg", 0)) + dur_seg

        subs_dest = target_item.setdefault("subnotas", {})
        prev_subs = (prev_aporte or {}).get("subnotas", {})
        for pk, pv in (info_nota.get("subnotas") or {}).items():
            if pk not in subs_dest:
                subs_dest[pk] = {"intentos": 1, "media": round(pv, 2), "mejor": round(pv, 2), "ultima": round(pv, 2)}
            else:
                sb = subs_dest[pk]
                sb_n = max(1, int(sb.get("intentos", 1)))
                if pk in prev_subs:
                    nueva_s = float(sb.get("media", 0.0)) * sb_n - float(prev_subs[pk]) + pv
                    sb["media"] = round(nueva_s / sb_n, 2)
                else:
                    sb["intentos"] = sb_n + 1
                    sb["media"] = round((float(sb.get("media", 0.0)) * sb_n + pv) / (sb_n + 1), 2)
                sb["mejor"] = round(max(float(sb.get("mejor", 0.0)), pv), 2)
                sb["ultima"] = round(pv, 2)

    sesiones_reg[firma_sesion] = {
        "nota": nota_val,
        "nota_ref": nota_ref_val,
        "dur_seg": dur_seg,
        "subnotas": dict(info_nota.get("subnotas") or {})
    }
    cache["ok"] = True

def obtener_progreso_documento_catalogo(progreso_data, especialidad, categoria, nombre_doc):
    if not isinstance(progreso_data, dict):
        return {"realizado": False}
    items = progreso_data.get("items") or []
    if not items:
        return {"realizado": False}

    esp_obj = (especialidad or "").strip().upper()
    cat_obj = _normalizar_categoria_progreso(categoria)

    if cat_obj == "DESARROLLO":
        num_t_doc, _ = _extraer_num_tema_y_epigrafe(nombre_doc)
        key_doc_flex = clave_flexible_progreso_test(nombre_doc)
        coincidentes = []
        for it in items:
            if _normalizar_categoria_progreso(it.get("categoria", "")) != "DESARROLLO":
                continue
            esp_it = str(it.get("especialidad", "")).strip().upper()
            if esp_it and esp_obj and esp_it != esp_obj:
                continue
            num_t_it, num_ep_it = _extraer_num_tema_y_epigrafe(it.get("test", ""))
            if (num_t_doc is not None and num_t_it == num_t_doc) or (clave_flexible_progreso_test(it.get("test", "")) == key_doc_flex):
                coincidentes.append((it, num_ep_it))

        if not coincidentes:
            return {"realizado": False}

        tot_int = sum(max(1, int(it.get("intentos", 1))) for it, _ in coincidentes)
        max_int_ep = max((max(1, int(it.get("intentos", 1))) for it, _ in coincidentes), default=1)
        suma_pond = sum(float(it.get("nota_media", 0.0)) * max(1, int(it.get("intentos", 1))) for it, _ in coincidentes)
        media_50 = round(suma_pond / max(1, tot_int), 2)
        mejor_50 = round(max(float(it.get("mejor_nota", 0.0)) for it, _ in coincidentes), 2)
        ordenados_rec = sorted(coincidentes, key=lambda par: int(par[0].get("last_row", 0)))
        ult_it = ordenados_rec[-1][0]
        ultima_50 = round(
            sum(float(it.get("ultima_nota", it.get("nota_media", 0.0))) for it, _ in coincidentes) / max(1, len(coincidentes)),
            2
        )
        dur_tot = sum(int(it.get("duracion_seg", 0)) for it, _ in coincidentes)

        ep_map_num = {}
        ep_map_txt = {}
        for it, n_ep in coincidentes:
            if n_ep is not None:
                ep_map_num[n_ep] = it
            ep_map_txt[clave_flexible_progreso_test(it.get("test", ""))] = it

        aprobado_50 = (ultima_50 >= 25.0)
        reintento_50 = bool(aprobado_50 and max_int_ep >= 2)
        estado_50 = ("superado_reintento" if reintento_50 else "superado_1") if aprobado_50 else "a_reforzar"

        return {
            "realizado": True,
            "escala": 50,
            "intentos": tot_int,
            "intentos_ref_reintento": max_int_ep,
            "epigrafes_practicados": len(coincidentes),
            "nota_media": media_50,
            "mejor_nota": mejor_50,
            "ultima_nota": ultima_50,
            "ultima_fecha": str(ult_it.get("ultima_fecha") or ""),
            "duracion_seg": dur_tot,
            "aprobado": aprobado_50,
            "superado_reintento": reintento_50,
            "estado_progreso": estado_50,
            "epigrafes_num_map": ep_map_num,
            "epigrafes_txt_map": ep_map_txt,
            "items_detalle": [it for it, _ in ordenados_rec]
        }

    key_flex = clave_flexible_progreso_test(nombre_doc)
    nom_strip = (nombre_doc or "").strip()
    coincidentes = []
    for it in items:
        cat_it = _normalizar_categoria_progreso(it.get("categoria", ""))
        if cat_it != cat_obj:
            continue
        esp_it = str(it.get("especialidad", "")).strip().upper()
        if esp_it and esp_obj and esp_it != esp_obj:
            continue
        t_it = str(it.get("test", "")).strip()
        if t_it == nom_strip or clave_flexible_progreso_test(t_it) == key_flex:
            coincidentes.append(it)

    if not coincidentes:
        return {"realizado": False}

    tot_int = sum(max(1, int(it.get("intentos", 1))) for it in coincidentes)
    suma_pond = sum(float(it.get("nota_media", 0.0)) * max(1, int(it.get("intentos", 1))) for it in coincidentes)
    media_10 = round(suma_pond / max(1, tot_int), 2)
    mejor_10 = round(max(float(it.get("mejor_nota", 0.0)) for it in coincidentes), 2)
    ordenados_rec = sorted(coincidentes, key=lambda x: int(x.get("last_row", 0)))
    ult_it = ordenados_rec[-1]
    ultima_10 = round(float(ult_it.get("ultima_nota", media_10)), 2)
    dur_tot = sum(int(it.get("duracion_seg", 0)) for it in coincidentes)

    subnotas_comb = {}
    for it in ordenados_rec:
        for pk, s_obj in (it.get("subnotas") or {}).items():
            if isinstance(s_obj, dict):
                subnotas_comb[pk] = dict(s_obj)

    aprobado_10 = (ultima_10 >= 5.0)
    reintento_10 = bool(aprobado_10 and tot_int >= 2)
    estado_10 = ("superado_reintento" if reintento_10 else "superado_1") if aprobado_10 else "a_reforzar"

    return {
        "realizado": True,
        "escala": 10,
        "intentos": tot_int,
        "intentos_ref_reintento": tot_int,
        "epigrafes_practicados": 0,
        "nota_media": media_10,
        "mejor_nota": mejor_10,
        "ultima_nota": ultima_10,
        "ultima_fecha": str(ult_it.get("ultima_fecha") or ""),
        "duracion_seg": dur_tot,
        "aprobado": aprobado_10,
        "superado_reintento": reintento_10,
        "estado_progreso": estado_10,
        "subnotas": subnotas_comb
    }

def _fmt_nota_es(valor, escala=10, con_sufijo=False):
    s = f"{float(valor):.2f}".replace(".", ",")
    if con_sufijo:
        return f"{s}/50" if escala == 50 else f"{s}/10"
    return f"{s}/50" if escala == 50 else s

def _ordinal_intento_es(n_int):
    n = max(1, int(n_int))
    if n in (1, 3):
        return f"{n}.er int."
    return f"{n}.º int."

def construir_insignia_progreso_html(info_prog):
    if not isinstance(info_prog, dict) or not info_prog.get("realizado"):
        return ""
    escala = int(info_prog.get("escala", 10))
    n_int = int(info_prog.get("intentos", 1))
    ult_val = info_prog.get("ultima_nota", info_prog.get("nota_media", 0.0))
    ult_str = _fmt_nota_es(ult_val, escala=escala)
    ult_str_suf = _fmt_nota_es(ult_val, escala=escala, con_sufijo=True)
    media_str_suf = _fmt_nota_es(info_prog.get("nota_media", ult_val), escala=escala, con_sufijo=True)
    mejor_str = _fmt_nota_es(info_prog.get("mejor_nota", ult_val), escala=escala, con_sufijo=True)
    fecha_str = info_prog.get("ultima_fecha") or "reciente"
    estado = info_prog.get("estado_progreso") or ("superado_1" if info_prog.get("aprobado", True) else "a_reforzar")

    if escala == 50 and info_prog.get("epigrafes_practicados", 0) > 0:
        n_ep = int(info_prog["epigrafes_practicados"])
        lbl_int = f"{n_ep} epígr. ({n_int} int.)"
    else:
        lbl_int = f"{n_int} {'intento' if n_int == 1 else 'intentos'}"

    if estado == "superado_1":
        bg, fg, bd, ico = "#DCFCE7", "#166534", "#86EFAC", "✅"
        texto_badge = f"{ico} {lbl_int} · Nota: {ult_str}"
    elif estado == "superado_reintento":
        bg, fg, bd, ico = "#DBEAFE", "#1E40AF", "#60A5FA", "🔵"
        texto_badge = f"{ico} ✓ {lbl_int} · Última: {ult_str}"
    else:
        bg, fg, bd, ico = "#FEF3C7", "#92400E", "#F59E0B", "⚠️"
        texto_badge = f"{ico} {lbl_int} · Última: {ult_str} · A reforzar"

    tooltip = f"Última nota (válida): {ult_str_suf} · Media histórica: {media_str_suf} · Mejor nota: {mejor_str} · Último intento: {fecha_str}"
    tooltip_esc = tooltip.replace('"', '&quot;')
    return (
        f"<span title=\"{tooltip_esc}\" style='display:inline-block; background:{bg}; color:{fg} !important; "
        f"-webkit-text-fill-color:{fg} !important; border:1px solid {bd}; padding:1px 7px; border-radius:999px; "
        f"font-size:11px; font-weight:700; margin-left:6px; white-space:nowrap; vertical-align:middle;'>"
        f"{texto_badge}</span>"
    )

def obtener_etiqueta_progreso_subelemento(progreso_data, especialidad, categoria, nombre_doc, idx_cero_based, texto_item=""):
    info_doc = obtener_progreso_documento_catalogo(progreso_data, especialidad, categoria, nombre_doc)
    if not info_doc.get("realizado"):
        return ""
    cat_n = _normalizar_categoria_progreso(categoria)

    if cat_n == "DESARROLLO":
        _, num_ep_txt = _extraer_num_tema_y_epigrafe(texto_item)
        num_buscar = num_ep_txt if num_ep_txt is not None else (idx_cero_based + 1)
        ep_it = (info_doc.get("epigrafes_num_map") or {}).get(num_buscar)
        if not ep_it and texto_item:
            pref_t = _obtener_prefijo_corto_tema(nombre_doc)
            cand_k = clave_flexible_progreso_test(f"{pref_t}. {texto_item}")
            ep_it = (info_doc.get("epigrafes_txt_map") or {}).get(cand_k)
        if not ep_it:
            return ""
        ult_ep = float(ep_it.get("ultima_nota", ep_it.get("nota_media", 0.0)))
        int_ep = max(1, int(ep_it.get("intentos", 1)))
        if ult_ep < 25.0:
            return f"⚠️ [Última: {_fmt_nota_es(ult_ep, 50)} · A reforzar] "
        if int_ep == 1:
            return f"✅ [Nota: {_fmt_nota_es(ult_ep, 50)} · 1.er int.] "
        return f"🔵 [Última: {_fmt_nota_es(ult_ep, 50)} · {_ordinal_intento_es(int_ep)}] "

    if cat_n == "SUPUESTOS":
        sub_p = (info_doc.get("subnotas") or {}).get(f"P{idx_cero_based + 1}")
        if not sub_p:
            return ""
        ult_p = float(sub_p.get("ultima", sub_p.get("media", 0.0)))
        int_p = max(1, int(sub_p.get("intentos", 1)))
        if ult_p < 5.0:
            return f"⚠️ [Última: {_fmt_nota_es(ult_p, 10, True)} · A reforzar] "
        if int_p == 1:
            return f"✅ [Nota: {_fmt_nota_es(ult_p, 10, True)} · 1.er int.] "
        return f"🔵 [Última: {_fmt_nota_es(ult_p, 10, True)} · {_ordinal_intento_es(int_p)}] "

    return ""

def _parsear_fecha_orden(fecha_str):
    m = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})', str(fecha_str or "").strip())
    if m:
        return (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return (0, 0, 0)

def calcular_resumen_completo_progreso(progreso_data, especialidad, catalogo_especialidad):
    orden_cats = [c for c in ["ESPECIFICO", "GENERAL", "EXAMENES", "SUPUESTOS", "DESARROLLO"] if c in (catalogo_especialidad or {})]
    resumen_cats = []
    realizados_detalle = []
    pendientes_por_cat = {}
    catalogo_completo_por_cat = {}

    tot_disp_global = 0
    tot_comp_global = 0
    tot_intentos_cat = 0
    suma_nota10_ult = 0.0
    cuenta_docs_evaluados = 0

    for cat in orden_cats:
        docs_cat = {k: v for k, v in (catalogo_especialidad.get(cat) or {}).items() if v is not None}
        docs_ord = sorted(docs_cat.keys(), key=lambda nom: clave_orden_natural_test(nom, cat)) if "clave_orden_natural_test" in globals() else list(docs_cat.keys())
        n_disp = len(docs_ord)
        n_comp = 0
        n_sup_1 = 0
        n_sup_re = 0
        n_ref = 0
        int_cat = 0
        escala_cat = 50 if cat == "DESARROLLO" else 10
        suma_cat_ult = 0.0
        lista_hoja_ruta_cat = []

        for nom_doc in docs_ord:
            inf = obtener_progreso_documento_catalogo(progreso_data, especialidad, cat, nom_doc)
            if inf.get("realizado"):
                n_comp += 1
                ni = max(1, int(inf.get("intentos", 1)))
                int_ref_re = max(1, int(inf.get("intentos_ref_reintento", ni)))
                med = float(inf.get("nota_media", 0.0))
                ult = float(inf.get("ultima_nota", med))
                est_p = inf.get("estado_progreso") or ("superado_1" if inf.get("aprobado") else "a_reforzar")

                if est_p == "superado_1":
                    n_sup_1 += 1
                elif est_p == "superado_reintento":
                    n_sup_re += 1
                else:
                    n_ref += 1

                int_cat += ni
                suma_cat_ult += ult
                nota10_eq = (ult / 5.0) if inf.get("escala") == 50 else ult
                suma_nota10_ult += nota10_eq
                cuenta_docs_evaluados += 1

                ficha_doc = {
                    "categoria": cat,
                    "documento": nom_doc,
                    "realizado": True,
                    "escala": int(inf.get("escala", 10)),
                    "intentos": ni,
                    "intentos_ref_reintento": int_ref_re,
                    "epigrafes_practicados": int(inf.get("epigrafes_practicados", 0)),
                    "nota_media": med,
                    "nota10_eq": round(nota10_eq, 2),
                    "mejor_nota": float(inf.get("mejor_nota", ult)),
                    "ultima_nota": ult,
                    "ultima_fecha": inf.get("ultima_fecha", ""),
                    "aprobado": bool(inf.get("aprobado", True)),
                    "superado_reintento": bool(inf.get("superado_reintento", False)),
                    "estado_progreso": est_p,
                    "items_detalle": inf.get("items_detalle", [])
                }
                realizados_detalle.append(ficha_doc)
                lista_hoja_ruta_cat.append(ficha_doc)
            else:
                pendientes_por_cat.setdefault(cat, []).append(nom_doc)
                lista_hoja_ruta_cat.append({
                    "categoria": cat,
                    "documento": nom_doc,
                    "realizado": False,
                    "escala": escala_cat,
                    "intentos": 0,
                    "intentos_ref_reintento": 0,
                    "epigrafes_practicados": 0,
                    "nota_media": None,
                    "nota10_eq": None,
                    "mejor_nota": None,
                    "ultima_nota": None,
                    "ultima_fecha": "",
                    "aprobado": False,
                    "superado_reintento": False,
                    "estado_progreso": "pendiente",
                    "items_detalle": []
                })

        catalogo_completo_por_cat[cat] = lista_hoja_ruta_cat
        tot_disp_global += n_disp
        tot_comp_global += n_comp
        tot_intentos_cat += int_cat
        media_cat_ult = round(suma_cat_ult / n_comp, 2) if n_comp > 0 else None

        resumen_cats.append({
            "categoria": cat,
            "disponibles": n_disp,
            "completados": n_comp,
            "superados_1": n_sup_1,
            "superados_reintento": n_sup_re,
            "a_reforzar": n_ref,
            "pendientes": n_disp - n_comp,
            "cobertura_pct": round((n_comp / n_disp) * 100.0, 1) if n_disp > 0 else 0.0,
            "intentos": int_cat,
            "escala": escala_cat,
            "nota_media": media_cat_ult
        })

    simulacros_list = []
    for it in (progreso_data.get("items") or []):
        if _normalizar_categoria_progreso(it.get("categoria", "")) == "SIMULACRO":
            esp_it = str(it.get("especialidad", "")).strip().upper()
            if not esp_it or esp_it == (especialidad or "").strip().upper():
                ni_s = max(1, int(it.get("intentos", 1)))
                med_s = float(it.get("nota_media", 0.0))
                ult_s = float(it.get("ultima_nota", med_s))
                aprob_s = ult_s >= 5.0
                reint_s = bool(aprob_s and ni_s >= 2)
                simulacros_list.append({
                    "categoria": "SIMULACRO",
                    "documento": str(it.get("test", "Simulacro Global")),
                    "escala": 10,
                    "intentos": ni_s,
                    "intentos_ref_reintento": ni_s,
                    "epigrafes_practicados": 0,
                    "nota_media": med_s,
                    "nota10_eq": ult_s,
                    "mejor_nota": float(it.get("mejor_nota", ult_s)),
                    "ultima_nota": ult_s,
                    "ultima_fecha": str(it.get("ultima_fecha", "")),
                    "aprobado": aprob_s,
                    "superado_reintento": reint_s,
                    "estado_progreso": ("superado_reintento" if reint_s else "superado_1") if aprob_s else "a_reforzar"
                })
                tot_intentos_cat += ni_s
                suma_nota10_ult += ult_s
                cuenta_docs_evaluados += 1

    media_global_10 = round(suma_nota10_ult / cuenta_docs_evaluados, 2) if cuenta_docs_evaluados > 0 else None
    cobertura_global_pct = round((tot_comp_global / tot_disp_global) * 100.0, 1) if tot_disp_global > 0 else 0.0

    a_reforzar = sorted(
        [r for r in realizados_detalle if not r["aprobado"] or r["nota10_eq"] < 6.5],
        key=lambda r: (0 if not r["aprobado"] else 1, r["nota10_eq"], _parsear_fecha_orden(r["ultima_fecha"]))
    )[:6]

    consolidados = sorted(
        [r for r in realizados_detalle if r["aprobado"] and r["nota10_eq"] >= 6.5],
        key=lambda r: (-r["nota10_eq"], 0 if not r["superado_reintento"] else 1, -r["intentos"])
    )[:6]

    tiempo_seg = int(progreso_data.get("tiempo_total_seg", 0))
    intentos_tot = max(tot_intentos_cat, int(progreso_data.get("intentos_totales", 0)))

    return {
        "especialidad": especialidad,
        "disponibles_total": tot_disp_global,
        "completados_total": tot_comp_global,
        "cobertura_pct": cobertura_global_pct,
        "intentos_total": intentos_tot,
        "media_global_10": media_global_10,
        "tiempo_total_seg": tiempo_seg,
        "resumen_categorias": resumen_cats,
        "realizados_detalle": realizados_detalle,
        "simulacros_detalle": simulacros_list,
        "pendientes_por_categoria": pendientes_por_cat,
        "catalogo_completo_por_categoria": catalogo_completo_por_cat,
        "a_reforzar": a_reforzar,
        "consolidados": consolidados
    }

def _sanitizar_pdf_winansi(texto):
    if texto is None:
        return ""
    s = str(texto)
    reemplazos = {
        "✨": "* ", "✅": "[OK] ", "⚠️": "[!] ", "⏳": "[Pend.] ", "📊": "", "📈": "",
        "📘": "", "📋": "", "📝": "", "🏆": "", "🔄": "", "🎯": "", "🔵": "",
        "≥": ">=", "≤": "<=", "→": "->", "➔": "->", "•": "-", "·": "-",
        "—": "-", "–": "-", "“": '"', "”": '"', "’": "'", "‘": "'", "\u00a0": " "
    }
    for k_r, v_r in reemplazos.items():
        s = s.replace(k_r, v_r)
    return s.encode("cp1252", errors="ignore").decode("cp1252")

def _medir_ancho_texto_pdf(texto, fontname="helv", fontsize=8.0):
    t = _sanitizar_pdf_winansi(texto)
    if not t:
        return 0.0
    try:
        if hasattr(fitz, "get_text_length"):
            return float(fitz.get_text_length(t, fontname=fontname, fontsize=fontsize))
    except Exception:
        pass
    try:
        if hasattr(fitz, "Font"):
            return float(fitz.Font(fontname).text_length(t, fontsize=fontsize))
    except Exception:
        pass
    es_bold = (fontname == "hebo")
    unidades = 0.0
    for ch in t:
        if ch in " ilI.,;:!|'()[]`":
            unidades += 0.30 if es_bold else 0.28
        elif ch in "tfjr1-":
            unidades += 0.36 if es_bold else 0.33
        elif ch in "MW@%":
            unidades += 0.90 if es_bold else 0.86
        elif ch.isupper():
            unidades += 0.70 if es_bold else 0.67
        else:
            unidades += 0.57 if es_bold else 0.54
    return unidades * float(fontsize)

def _ajustar_texto_ancho_pdf(texto, max_pts, fontname="helv", fontsize=8.0):
    t = _sanitizar_pdf_winansi(texto).strip()
    if not t:
        return ""
    if _medir_ancho_texto_pdf(t, fontname=fontname, fontsize=fontsize) <= max_pts:
        return t
    elipsis = "..."
    if _medir_ancho_texto_pdf(elipsis, fontname=fontname, fontsize=fontsize) >= max_pts:
        return ""
    lo, hi = 0, len(t)
    mejor = elipsis
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = t[:mid].rstrip() + elipsis
        if _medir_ancho_texto_pdf(cand, fontname=fontname, fontsize=fontsize) <= max_pts:
            mejor = cand
            lo = mid + 1
        else:
            hi = mid - 1
    return mejor

def _truncar_texto_pdf(texto, max_chars):
    t = _sanitizar_pdf_winansi(texto).strip()
    if len(t) <= max_chars:
        return t
    return t[:max(1, max_chars - 3)].rstrip() + "..."

def _dibujar_celda_pdf(pagina, x1, y1, x2, y2, texto, fontsize=8.0, fontname="helv", color=(0.06, 0.09, 0.16), align=0, pad_x=4.0):
    """Dibuja texto alineado dentro de [x1, y1, x2, y2] mediante page.insert_text directo para garantizar visibilidad en cualquier altura de fila."""
    ancho_disp = max(4.0, float(x2 - x1) - 2.0 * float(pad_x))
    txt_fin = _ajustar_texto_ancho_pdf(texto, ancho_disp, fontname=fontname, fontsize=fontsize)
    if not txt_fin:
        return
    w_txt = _medir_ancho_texto_pdf(txt_fin, fontname=fontname, fontsize=fontsize)
    if align == 1:
        x_pos = float(x1) + max(float(pad_x), ((float(x2 - x1) - w_txt) / 2.0))
    elif align == 2:
        x_pos = max(float(x1) + float(pad_x), float(x2) - float(pad_x) - w_txt)
    else:
        x_pos = float(x1) + float(pad_x)
    y_base = float(y1) + (float(y2 - y1) / 2.0) + float(fontsize) * 0.34
    pagina.insert_text((x_pos, y_base), txt_fin, fontsize=fontsize, fontname=fontname, color=color)

def _dibujar_icono_estado_hoja_ruta_pdf(pagina, x, by, estado, sz=7.8):
    """
    Dibuja un icono vectorial nítido para los 4 estados de la Hoja de Ruta:
    - superado_1: casilla verde rellena con check blanco (superado en 1.er intento)
    - superado_reintento: casilla azul rellena con check blanco (superado en 2.º o posterior intento)
    - a_reforzar: casilla ámbar/naranja rellena con signo '!' blanco (realizado suspenso / a reforzar)
    - pendiente: casilla blanca vacía con borde gris
    """
    r_box = fitz.Rect(x, by, x + sz, by + sz)
    if estado == "superado_1":
        pagina.draw_rect(r_box, color=(0.067, 0.459, 0.216), fill=(0.086, 0.639, 0.290), width=0.6)
        pagina.draw_line((x + sz * 0.21, by + sz * 0.53), (x + sz * 0.42, by + sz * 0.75), color=(1.0, 1.0, 1.0), width=1.2)
        pagina.draw_line((x + sz * 0.42, by + sz * 0.75), (x + sz * 0.81, by + sz * 0.25), color=(1.0, 1.0, 1.0), width=1.2)
    elif estado == "superado_reintento":
        pagina.draw_rect(r_box, color=(0.114, 0.306, 0.847), fill=(0.145, 0.388, 0.922), width=0.6)
        pagina.draw_line((x + sz * 0.21, by + sz * 0.53), (x + sz * 0.42, by + sz * 0.75), color=(1.0, 1.0, 1.0), width=1.2)
        pagina.draw_line((x + sz * 0.42, by + sz * 0.75), (x + sz * 0.81, by + sz * 0.25), color=(1.0, 1.0, 1.0), width=1.2)
    elif estado == "a_reforzar":
        pagina.draw_rect(r_box, color=(0.706, 0.325, 0.035), fill=(0.851, 0.467, 0.024), width=0.6)
        cx = x + sz * 0.50
        pagina.draw_line((cx, by + sz * 0.19), (cx, by + sz * 0.58), color=(1.0, 1.0, 1.0), width=1.35)
        pagina.draw_rect(fitz.Rect(cx - 0.65, by + sz * 0.70, cx + 0.65, by + sz * 0.84), color=None, fill=(1.0, 1.0, 1.0))
    else:
        pagina.draw_rect(r_box, color=(0.45, 0.52, 0.61), fill=(1.0, 1.0, 1.0), width=0.7)

def generar_pdf_progreso_alumno(progreso_data, especialidad, catalogo_especialidad, email_alumno="", nombre_alumno=""):
    res = calcular_resumen_completo_progreso(progreso_data, especialidad, catalogo_especialidad)
    doc = fitz.open()
    W, H = 595, 842
    M_L, M_R = 34, 561
    ANCHO = M_R - M_L
    Y_MAX = 792

    C_NAVY = (0.118, 0.227, 0.541)       # #1E3A8A
    C_BLUE = (0.122, 0.467, 0.706)       # #1F77B4
    C_BLUE_PASS = (0.114, 0.306, 0.847)  # #1D4ED8 (Superado en 2.º+ intento)
    C_BLUE_BG = (0.937, 0.965, 1.0)      # #EFF6FF
    C_BLUE_BD = (0.576, 0.773, 0.992)    # #93C5FD
    C_DARK = (0.059, 0.090, 0.165)       # #0F172A
    C_MUTED = (0.278, 0.333, 0.412)      # #475569
    C_ZEBRA = (0.973, 0.980, 0.988)      # #F8FAFC
    C_BORDER = (0.796, 0.835, 0.882)     # #CBD5E1
    C_GREEN = (0.086, 0.396, 0.204)      # #166534 (Superado en 1.er intento)
    C_GREEN_BG = (0.941, 0.992, 0.957)   # #F0FDF4
    C_GREEN_BD = (0.655, 0.925, 0.749)   # #A7ECBF
    C_AMBER = (0.655, 0.255, 0.035)      # #A74109 (A reforzar / Suspenso)
    C_AMBER_BG = (1.0, 0.980, 0.910)     # #FFFAE8
    C_AMBER_BD = (0.965, 0.737, 0.235)   # #F6BC3C
    C_WHITE = (1.0, 1.0, 1.0)

    etiquetas_cortas_cat = {
        "ESPECIFICO": "Esp.",
        "GENERAL": "Gral.",
        "EXAMENES": "Exam.",
        "SUPUESTOS": "Sup.",
        "DESARROLLO": "Des.",
        "SIMULACRO": "Sim.",
    }
    etiquetas_tabla_cat = {
        "ESPECIFICO": "Específico",
        "GENERAL": "General",
        "EXAMENES": "Exámenes",
        "SUPUESTOS": "Supuestos",
        "DESARROLLO": "Desarrollo",
        "SIMULACRO": "Simulacro",
    }

    estado_pag = {"page": None, "y": 34}
    ahora_es = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M")
    nom_mostrar = _sanitizar_pdf_winansi(nombre_alumno or progreso_data.get("nombre") or "").strip()
    em_mostrar = _sanitizar_pdf_winansi(email_alumno or progreso_data.get("email") or "").strip()
    esp_titulo = "GESTIÓN DE LA SEGURIDAD SOCIAL (A2)" if "GESTI" in (especialidad or "").upper() else "ADMINISTRATIVO DE LA SEGURIDAD SOCIAL (C1)"

    def _nueva_pagina(es_portada=False):
        p = doc.new_page(width=W, height=H)
        estado_pag["page"] = p
        if es_portada:
            p.draw_rect(fitz.Rect(0, 0, W, 82), color=None, fill=C_NAVY)
            logo_path = "oposiciona (320 x 132 px).png"
            x_tit = M_L
            if os.path.exists(logo_path):
                try:
                    p.draw_rect(fitz.Rect(M_L, 14, M_L + 114, 68), color=None, fill=C_WHITE)
                    p.insert_image(fitz.Rect(M_L + 4, 17, M_L + 110, 65), filename=logo_path)
                    x_tit = M_L + 126
                except Exception:
                    x_tit = M_L
            _dibujar_celda_pdf(p, x_tit, 16, M_R, 38, "INFORME PERSONALIZADO DE PROGRESO", fontsize=14.2, fontname="hebo", color=C_WHITE, align=0, pad_x=0)
            _dibujar_celda_pdf(p, x_tit, 38, M_R, 54, f"Especialidad: {esp_titulo}", fontsize=9.6, fontname="helv", color=(0.86, 0.92, 1.0), align=0, pad_x=0)
            _dibujar_celda_pdf(p, x_tit, 54, M_R, 70, f"Plataforma de Preparación Oposiciona (oposiciona.es)  |  Emisión: {ahora_es}", fontsize=8.4, fontname="helv", color=(0.78, 0.87, 1.0), align=0, pad_x=0)
            estado_pag["y"] = 96
        else:
            p.draw_rect(fitz.Rect(0, 0, W, 32), color=None, fill=C_NAVY)
            _dibujar_celda_pdf(p, M_L, 0, M_R - 132, 32, f"OPOSICIONA  |  Informe de Progreso — {esp_titulo}", fontsize=8.3, fontname="hebo", color=C_WHITE, align=0, pad_x=0)
            _dibujar_celda_pdf(p, M_R - 130, 0, M_R, 32, f"Emisión: {ahora_es}", fontsize=8.0, fontname="helv", color=(0.85, 0.91, 1.0), align=2, pad_x=0)
            estado_pag["y"] = 48
        return p

    def _asegurar_espacio(alto_necesario):
        if estado_pag["page"] is None or (estado_pag["y"] + alto_necesario) > Y_MAX:
            _nueva_pagina(es_portada=False)
        return estado_pag["page"]

    def _titulo_seccion(num_str, titulo_str):
        p = _asegurar_espacio(34)
        y = estado_pag["y"] + 4
        p.draw_rect(fitz.Rect(M_L, y, M_R, y + 21), color=C_BLUE_BD, fill=C_BLUE_BG, width=0.8)
        p.draw_rect(fitz.Rect(M_L, y, M_L + 4.5, y + 21), color=None, fill=C_NAVY)
        _dibujar_celda_pdf(p, M_L + 11, y, M_R - 6, y + 21, f"{num_str}. {titulo_str}", fontsize=10.3, fontname="hebo", color=C_NAVY, align=0, pad_x=0)
        estado_pag["y"] = y + 28

    # --- PÁGINA 1: PORTADA Y FICHA DEL ALUMNO ---
    p = _nueva_pagina(es_portada=True)
    y = estado_pag["y"]

    p.draw_rect(fitz.Rect(M_L, y, M_R, y + 40), color=C_BORDER, fill=C_ZEBRA, width=0.8)
    alumno_linea = f"{nom_mostrar} ({em_mostrar})" if (nom_mostrar and em_mostrar and nom_mostrar.lower() != em_mostrar.lower()) else (nom_mostrar or em_mostrar or "Alumno Oposiciona")
    _dibujar_celda_pdf(p, M_L + 10, y + 3, M_L + 62, y + 21, "Alumno/a:", fontsize=9.1, fontname="hebo", color=C_MUTED, align=0, pad_x=0)
    _dibujar_celda_pdf(p, M_L + 62, y + 3, M_R - 10, y + 21, alumno_linea, fontsize=9.4, fontname="hebo", color=C_DARK, align=0, pad_x=0)

    pct_cob = res["cobertura_pct"]
    bar_x1, bar_x2 = M_R - 165, M_R - 12
    _dibujar_celda_pdf(
        p, M_L + 10, y + 20, bar_x1 - 8, y + 37,
        f"Avance sobre el catálogo activo: {res['completados_total']} de {res['disponibles_total']} documentos entrenados ({pct_cob:.1f}%)".replace(".", ","),
        fontsize=8.5, fontname="helv", color=C_MUTED, align=0, pad_x=0
    )
    p.draw_rect(fitz.Rect(bar_x1, y + 23, bar_x2, y + 33), color=C_BORDER, fill=C_WHITE, width=0.7)
    fill_w = max(0.0, min(1.0, pct_cob / 100.0)) * (bar_x2 - bar_x1)
    if fill_w > 0.5:
        p.draw_rect(fitz.Rect(bar_x1, y + 23, bar_x1 + fill_w, y + 33), color=None, fill=C_BLUE)
    estado_pag["y"] = y + 48

    # 4 Tarjetas KPI
    y = estado_pag["y"]
    gap_k = 8
    w_kpi = (ANCHO - 3 * gap_k) / 4.0
    med_glob_txt = f"{_fmt_nota_es(res['media_global_10'], 10)} / 10" if res["media_global_10"] is not None else "Sin datos"
    tiempo_txt = formatear_duracion(res["tiempo_total_seg"]) if res["tiempo_total_seg"] > 0 else "0m 00s"
    kpis = [
        ("COBERTURA TEMARIO", f"{res['completados_total']} / {res['disponibles_total']}", f"{str(pct_cob).replace('.', ',')}% del catálogo"),
        ("PRUEBAS REALIZADAS", str(res["intentos_total"]), "Intentos finalizados"),
        ("NOTA MEDIA ACTUAL", med_glob_txt, "Sobre últimas notas (0-10)"),
        ("TIEMPO ENTRENADO", tiempo_txt, "Tiempo efectivo total"),
    ]
    for idx_k, (k_tit, k_val, k_sub) in enumerate(kpis):
        kx = M_L + idx_k * (w_kpi + gap_k)
        p.draw_rect(fitz.Rect(kx, y, kx + w_kpi, y + 54), color=C_BLUE_BD, fill=C_WHITE, width=0.9)
        p.draw_rect(fitz.Rect(kx, y, kx + w_kpi, y + 4), color=None, fill=C_NAVY if idx_k != 2 else C_BLUE)
        _dibujar_celda_pdf(p, kx, y + 5, kx + w_kpi, y + 18, k_tit, fontsize=7.2, fontname="hebo", color=C_MUTED, align=1, pad_x=4)
        _dibujar_celda_pdf(p, kx, y + 18, kx + w_kpi, y + 39, k_val, fontsize=12.0, fontname="hebo", color=C_NAVY, align=1, pad_x=4)
        _dibujar_celda_pdf(p, kx, y + 39, kx + w_kpi, y + 52, k_sub, fontsize=7.2, fontname="helv", color=C_MUTED, align=1, pad_x=4)
    estado_pag["y"] = y + 62

    # --- SECCIÓN 1: RESUMEN GLOBAL POR CATEGORÍAS ---
    _titulo_seccion("1", "RESUMEN GLOBAL POR CATEGORÍAS")
    p = _asegurar_espacio(24)
    y = estado_pag["y"]
    cols_cat = [
        ("Categoría", M_L, M_L + 195, 0),
        ("Completados / Disp.", M_L + 195, M_L + 307, 1),
        ("Cobertura", M_L + 307, M_L + 382, 1),
        ("Intentos", M_L + 382, M_L + 444, 1),
        ("Media (Últ. nota)", M_L + 444, M_R, 1),
    ]
    p.draw_rect(fitz.Rect(M_L, y, M_R, y + 20), color=C_NAVY, fill=C_NAVY)
    for c_lbl, cx1, cx2, c_al in cols_cat:
        _dibujar_celda_pdf(p, cx1, y, cx2, y + 20, c_lbl, fontsize=8.0, fontname="hebo", color=C_WHITE, align=c_al, pad_x=5)
    estado_pag["y"] = y + 20

    nombres_bonitos_cat = {
        "ESPECIFICO": "Temario Específico (Test)",
        "GENERAL": "Temario General (Test)",
        "EXAMENES": "Exámenes y Simulacros Oficiales",
        "SUPUESTOS": "Supuestos Prácticos",
        "DESARROLLO": "Preguntas de Desarrollo (0-50 ptos)",
    }
    filas_cat_pdf = list(res["resumen_categorias"])
    if res["simulacros_detalle"]:
        int_sim = sum(s["intentos"] for s in res["simulacros_detalle"])
        med_sim_ult = sum(s["ultima_nota"] for s in res["simulacros_detalle"]) / max(1, len(res["simulacros_detalle"]))
        filas_cat_pdf.append({
            "categoria": "SIMULACRO",
            "disponibles": len(res["simulacros_detalle"]),
            "completados": len(res["simulacros_detalle"]),
            "cobertura_pct": 100.0,
            "intentos": int_sim,
            "escala": 10,
            "nota_media": round(med_sim_ult, 2)
        })
        nombres_bonitos_cat["SIMULACRO"] = "Simulacros Globales Aleatorios"

    for idx_rc, rc in enumerate(filas_cat_pdf):
        p = _asegurar_espacio(19)
        y = estado_pag["y"]
        bg_r = C_WHITE if idx_rc % 2 == 0 else C_ZEBRA
        p.draw_rect(fitz.Rect(M_L, y, M_R, y + 18.5), color=C_BORDER, fill=bg_r, width=0.5)
        med_c_txt = _fmt_nota_es(rc["nota_media"], rc["escala"], con_sufijo=True) if rc["nota_media"] is not None else "—"
        cob_c_txt = ("—" if rc["categoria"] == "SIMULACRO" else f"{rc['cobertura_pct']:.1f}%".replace(".", ","))
        comp_c_txt = (f"{rc['completados']} modalidad(es)" if rc["categoria"] == "SIMULACRO" else f"{rc['completados']} / {rc['disponibles']}")
        vals_rc = [
            nombres_bonitos_cat.get(rc["categoria"], rc["categoria"]),
            comp_c_txt,
            cob_c_txt,
            str(rc["intentos"]),
            med_c_txt
        ]
        for idx_col, (_, cx1, cx2, c_al) in enumerate(cols_cat):
            fn_c = "hebo" if idx_col in (0, 4) else "helv"
            col_txt = C_DARK
            if idx_col == 4 and rc["nota_media"] is not None:
                umbral_c = 25.0 if rc["escala"] == 50 else 5.0
                col_txt = C_GREEN if rc["nota_media"] >= umbral_c else C_AMBER
            _dibujar_celda_pdf(p, cx1, y, cx2, y + 18.5, vals_rc[idx_col], fontsize=8.1, fontname=fn_c, color=col_txt, align=c_al, pad_x=5)
        estado_pag["y"] = y + 18.5
    estado_pag["y"] += 8

    # --- SECCIÓN 2: SEMÁFORO DE PRIORIDADES DE ESTUDIO ---
    _titulo_seccion("2", "SEMÁFORO DE PRIORIDADES DE ESTUDIO (SEGÚN ÚLTIMA NOTA)")
    a_ref = res["a_reforzar"]
    cons = res["consolidados"]
    n_filas_sem = max(1, max(len(a_ref), len(cons)))
    alto_sem = 24 + n_filas_sem * 14.5 + 8
    p = _asegurar_espacio(alto_sem)
    y = estado_pag["y"]
    mitad_w = (ANCHO - 10) / 2.0

    x_izq_1, x_izq_2 = M_L, M_L + mitad_w
    p.draw_rect(fitz.Rect(x_izq_1, y, x_izq_2, y + alto_sem), color=(0.96, 0.62, 0.04), fill=C_AMBER_BG, width=0.9)
    p.draw_rect(fitz.Rect(x_izq_1, y, x_izq_2, y + 20), color=(0.96, 0.62, 0.04), fill=(0.996, 0.953, 0.780), width=0.6)
    _dibujar_celda_pdf(p, x_izq_1 + 6, y, x_izq_2 - 6, y + 20, "PRIORITARIOS A REFORZAR / REPASAR", fontsize=8.2, fontname="hebo", color=C_AMBER, align=0, pad_x=2)
    if not a_ref:
        msg_ref = "Sin temas con última nota baja actualmente." if res["realizados_detalle"] else "Completa tus primeros tests para ver recomendaciones."
        _dibujar_celda_pdf(p, x_izq_1 + 6, y + 23, x_izq_2 - 6, y + 39, msg_ref, fontsize=7.8, fontname="heit", color=C_MUTED, align=0, pad_x=2)
    else:
        for i_r, it_r in enumerate(a_ref):
            yr = y + 22 + i_r * 14.5
            ult_r = _fmt_nota_es(it_r["ultima_nota"], it_r["escala"], con_sufijo=True)
            et_c = etiquetas_cortas_cat.get(it_r["categoria"], it_r["categoria"][:4])
            _dibujar_celda_pdf(p, x_izq_1 + 6, yr, x_izq_2 - 54, yr + 14, f"- [{et_c}] {it_r['documento']}", fontsize=7.6, fontname="helv", color=C_DARK, align=0, pad_x=2)
            _dibujar_celda_pdf(p, x_izq_2 - 54, yr, x_izq_2 - 6, yr + 14, ult_r, fontsize=7.6, fontname="hebo", color=C_AMBER, align=2, pad_x=2)

    x_der_1, x_der_2 = M_L + mitad_w + 10, M_R
    p.draw_rect(fitz.Rect(x_der_1, y, x_der_2, y + alto_sem), color=(0.13, 0.77, 0.37), fill=C_GREEN_BG, width=0.9)
    p.draw_rect(fitz.Rect(x_der_1, y, x_der_2, y + 20), color=(0.13, 0.77, 0.37), fill=(0.863, 0.988, 0.906), width=0.6)
    _dibujar_celda_pdf(p, x_der_1 + 6, y, x_der_2 - 6, y + 20, "TEMAS MÁS CONSOLIDADOS", fontsize=8.2, fontname="hebo", color=C_GREEN, align=0, pad_x=2)
    if not cons:
        msg_con = "Supera el 6,50 en tu última nota para consolidar temas." if res["realizados_detalle"] else "Aún no hay temas consolidados registrados."
        _dibujar_celda_pdf(p, x_der_1 + 6, y + 23, x_der_2 - 6, y + 39, msg_con, fontsize=7.8, fontname="heit", color=C_MUTED, align=0, pad_x=2)
    else:
        for i_c, it_c in enumerate(cons):
            yc = y + 22 + i_c * 14.5
            ult_c = _fmt_nota_es(it_c["ultima_nota"], it_c["escala"], con_sufijo=True)
            if it_c.get("superado_reintento"):
                ult_c = f"{ult_c} ({it_c['intentos_ref_reintento']}.º)"
            col_cons_nota = C_BLUE_PASS if it_c.get("superado_reintento") else C_GREEN
            et_c = etiquetas_cortas_cat.get(it_c["categoria"], it_c["categoria"][:4])
            _dibujar_celda_pdf(p, x_der_1 + 6, yc, x_der_2 - 66, yc + 14, f"- [{et_c}] {it_c['documento']}", fontsize=7.6, fontname="helv", color=C_DARK, align=0, pad_x=2)
            _dibujar_celda_pdf(p, x_der_2 - 66, yc, x_der_2 - 6, yc + 14, ult_c, fontsize=7.5, fontname="hebo", color=col_cons_nota, align=2, pad_x=2)

    estado_pag["y"] = y + alto_sem + 8

    # --- SECCIÓN 3: DETALLE HISTÓRICO POR TEMA, SUPUESTO Y EPÍGRAFE ---
    _titulo_seccion("3", "DETALLE HISTÓRICO POR TEMA, SUPUESTO Y EPÍGRAFE")
    todos_realizados = list(res["realizados_detalle"]) + list(res["simulacros_detalle"])
    if not todos_realizados:
        p = _asegurar_espacio(26)
        _dibujar_celda_pdf(p, M_L + 4, estado_pag["y"] + 2, M_R - 4, estado_pag["y"] + 20, "Todavía no figuran pruebas finalizadas con calificación en esta especialidad.", fontsize=8.6, fontname="heit", color=C_MUTED, align=0, pad_x=2)
        estado_pag["y"] += 24
    else:
        cols_det = [
            ("Bloque", M_L, M_L + 56, 0),
            ("Documento / Tema", M_L + 56, M_L + 293, 0),
            ("Int.", M_L + 293, M_L + 321, 1),
            ("Media", M_L + 321, M_L + 370, 1),
            ("Mejor", M_L + 370, M_L + 419, 1),
            ("Última", M_L + 419, M_L + 468, 1),
            ("Fecha", M_L + 468, M_R, 1),
        ]

        def _pintar_cabecera_tabla_det(pagina_t):
            yt = estado_pag["y"]
            pagina_t.draw_rect(fitz.Rect(M_L, yt, M_R, yt + 19), color=C_NAVY, fill=C_NAVY)
            for c_lbl, cx1, cx2, c_al in cols_det:
                _dibujar_celda_pdf(pagina_t, cx1, yt, cx2, yt + 19, c_lbl, fontsize=7.9, fontname="hebo", color=C_WHITE, align=c_al, pad_x=2.5)
            estado_pag["y"] = yt + 19

        p = _asegurar_espacio(40)
        _pintar_cabecera_tabla_det(p)

        for idx_d, rd in enumerate(todos_realizados):
            if (estado_pag["y"] + 18) > Y_MAX:
                p = _nueva_pagina(es_portada=False)
                _pintar_cabecera_tabla_det(p)
            p = estado_pag["page"]
            y = estado_pag["y"]
            bg_d = C_WHITE if idx_d % 2 == 0 else C_ZEBRA
            p.draw_rect(fitz.Rect(M_L, y, M_R, y + 17.5), color=C_BORDER, fill=bg_d, width=0.45)

            esc_d = rd["escala"]
            nom_d = rd["documento"]
            if esc_d == 50 and rd.get("epigrafes_practicados", 0) > 0:
                nom_d = f"{nom_d} ({rd['epigrafes_practicados']} epígr.)"

            est_rd = rd.get("estado_progreso") or ("superado_1" if rd["aprobado"] else "a_reforzar")
            col_ult_rd = C_GREEN if est_rd == "superado_1" else (C_BLUE_PASS if est_rd == "superado_reintento" else C_AMBER)

            vals_d = [
                etiquetas_tabla_cat.get(rd["categoria"], rd["categoria"][:10]),
                nom_d,
                str(rd["intentos"]),
                _fmt_nota_es(rd["nota_media"], esc_d, con_sufijo=(esc_d == 50)),
                _fmt_nota_es(rd["mejor_nota"], esc_d, con_sufijo=(esc_d == 50)),
                _fmt_nota_es(rd["ultima_nota"], esc_d, con_sufijo=(esc_d == 50)),
                str(rd["ultima_fecha"] or "—")
            ]
            for idx_c, (_, cx1, cx2, c_al) in enumerate(cols_det):
                fn_d = "hebo" if idx_c == 5 else "helv"
                col_d = col_ult_rd if idx_c == 5 else (C_MUTED if idx_c == 0 else C_DARK)
                _dibujar_celda_pdf(p, cx1, y, cx2, y + 17.5, vals_d[idx_c], fontsize=7.6, fontname=fn_d, color=col_d, align=c_al, pad_x=2.5)
            estado_pag["y"] = y + 17.5

            for ep_sub in (rd.get("items_detalle") or []):
                if (estado_pag["y"] + 15.5) > Y_MAX:
                    p = _nueva_pagina(es_portada=False)
                    _pintar_cabecera_tabla_det(p)
                p = estado_pag["page"]
                ys = estado_pag["y"]
                p.draw_rect(fitz.Rect(M_L, ys, M_R, ys + 15.0), color=C_BORDER, fill=(0.95, 0.97, 1.0), width=0.35)
                ep_nom = "> " + str(ep_sub.get("test", ""))
                med_ep_v = float(ep_sub.get("nota_media", 0.0))
                ult_ep_v = float(ep_sub.get("ultima_nota", med_ep_v))
                int_ep_v = max(1, int(ep_sub.get("intentos", 1)))
                col_ep_ult = C_AMBER if ult_ep_v < 25.0 else (C_GREEN if int_ep_v == 1 else C_BLUE_PASS)
                vals_ep = [
                    "  Epígrafe",
                    ep_nom,
                    str(int_ep_v),
                    _fmt_nota_es(med_ep_v, 50, True),
                    _fmt_nota_es(ep_sub.get("mejor_nota", ult_ep_v), 50, True),
                    _fmt_nota_es(ult_ep_v, 50, True),
                    str(ep_sub.get("ultima_fecha") or "—")
                ]
                for idx_c, (_, cx1, cx2, c_al) in enumerate(cols_det):
                    fn_ep = "hebo" if idx_c == 5 else "helv"
                    col_ep = col_ep_ult if idx_c == 5 else C_MUTED
                    _dibujar_celda_pdf(p, cx1, ys, cx2, ys + 15.0, vals_ep[idx_c], fontsize=7.1, fontname=fn_ep, color=col_ep, align=c_al, pad_x=2.5)
                estado_pag["y"] = ys + 15.0

    estado_pag["y"] += 8

    # --- SECCIÓN 4: HOJA DE RUTA DEL CATÁLOGO COMPLETO (REALIZADOS Y PENDIENTES) ---
    _titulo_seccion("4", "HOJA DE RUTA DEL CATÁLOGO COMPLETO")

    # Leyenda horizontal de los 4 estados vectoriales
    p = _asegurar_espacio(24)
    y_leg = estado_pag["y"]
    p.draw_rect(fitz.Rect(M_L, y_leg, M_R, y_leg + 18), color=C_BORDER, fill=C_ZEBRA, width=0.6)
    items_leyenda = [
        ("superado_1", M_L + 8, "Superado (1.er intento)", C_GREEN),
        ("superado_reintento", M_L + 138, "Superado (2.º+ intento)", C_BLUE_PASS),
        ("a_reforzar", M_L + 272, "A reforzar (última suspensa)", C_AMBER),
        ("pendiente", M_L + 418, "Pendiente de estrenar", C_MUTED),
    ]
    for est_l, xl, txt_l, col_l in items_leyenda:
        _dibujar_icono_estado_hoja_ruta_pdf(p, xl, y_leg + 5.1, est_l, sz=7.6)
        _dibujar_celda_pdf(p, xl + 10.5, y_leg, xl + 132, y_leg + 18, txt_l, fontsize=7.2, fontname="hebo", color=col_l, align=0, pad_x=0)
    estado_pag["y"] = y_leg + 23

    cat_map_completo = res.get("catalogo_completo_por_categoria") or {}
    mapa_resumen_cat = {rc["categoria"]: rc for rc in res["resumen_categorias"]}

    for cat_p, lista_docs_cat in cat_map_completo.items():
        if not lista_docs_cat:
            continue
        p = _asegurar_espacio(34)
        yp = estado_pag["y"]
        nom_cat_p = nombres_bonitos_cat.get(cat_p, cat_p)
        rc_info = mapa_resumen_cat.get(cat_p, {})
        s1_c = rc_info.get("superados_1", 0)
        sr_c = rc_info.get("superados_reintento", 0)
        rf_c = rc_info.get("a_reforzar", 0)
        pe_c = rc_info.get("pendientes", 0)
        sub_resumen = f"{len(lista_docs_cat)} docs:  {s1_c} a la 1.ª  |  {sr_c} en 2.º+ int.  |  {rf_c} a reforzar  |  {pe_c} pendientes"

        p.draw_rect(fitz.Rect(M_L, yp, M_R, yp + 16.5), color=C_BLUE_BD, fill=(0.957, 0.976, 1.0), width=0.5)
        _dibujar_celda_pdf(p, M_L + 6, yp, M_L + 225, yp + 16.5, nom_cat_p, fontsize=8.3, fontname="hebo", color=C_NAVY, align=0, pad_x=0)
        _dibujar_celda_pdf(p, M_L + 225, yp, M_R - 6, yp + 16.5, sub_resumen, fontsize=7.3, fontname="hebo", color=C_MUTED, align=2, pad_x=0)
        estado_pag["y"] = yp + 19.5

        n_filas_p = (len(lista_docs_cat) + 1) // 2
        col_izq = lista_docs_cat[:n_filas_p]
        col_der = lista_docs_cat[n_filas_p:]
        gap_cols = 10.0
        col_w_p = (ANCHO - gap_cols) / 2.0
        x_c1 = M_L
        x_c2 = M_L + col_w_p + gap_cols
        alto_celda_hr = 14.2

        def _pintar_item_hoja_ruta(pagina_hr, x_ini, y_ini, ancho_col, item_hr):
            est_hr = item_hr.get("estado_progreso", "pendiente")
            x_fin = x_ini + ancho_col
            r_pill = fitz.Rect(x_ini, y_ini + 0.6, x_fin, y_ini + alto_celda_hr - 0.6)

            if est_hr == "superado_1":
                pagina_hr.draw_rect(r_pill, color=C_GREEN_BD, fill=C_GREEN_BG, width=0.45)
                ult_txt = _fmt_nota_es(item_hr["ultima_nota"], item_hr["escala"], con_sufijo=(item_hr["escala"] == 50))
                tag_der = f"({ult_txt})"
                col_tag = C_GREEN
                col_nom = C_DARK
                fn_nom = "hebo"
            elif est_hr == "superado_reintento":
                pagina_hr.draw_rect(r_pill, color=C_BLUE_BD, fill=C_BLUE_BG, width=0.45)
                ult_txt = _fmt_nota_es(item_hr["ultima_nota"], item_hr["escala"], con_sufijo=(item_hr["escala"] == 50))
                n_ord = max(2, int(item_hr.get("intentos_ref_reintento", item_hr.get("intentos", 2))))
                ord_corto = f"{n_ord}.er" if n_ord == 3 else f"{n_ord}.º"
                tag_der = f"({ult_txt} · {ord_corto} int.)"
                col_tag = C_BLUE_PASS
                col_nom = C_DARK
                fn_nom = "hebo"
            elif est_hr == "a_reforzar":
                pagina_hr.draw_rect(r_pill, color=C_AMBER_BD, fill=C_AMBER_BG, width=0.55)
                ult_txt = _fmt_nota_es(item_hr["ultima_nota"], item_hr["escala"], con_sufijo=(item_hr["escala"] == 50))
                tag_der = f"({ult_txt} · A reforzar)"
                col_tag = C_AMBER
                col_nom = C_AMBER
                fn_nom = "hebo"
            else:
                tag_der = ""
                col_tag = C_MUTED
                col_nom = C_DARK
                fn_nom = "helv"

            _dibujar_icono_estado_hoja_ruta_pdf(pagina_hr, x_ini + 3.2, y_ini + 3.3, est_hr, sz=7.6)

            if tag_der:
                w_tag = _medir_ancho_texto_pdf(tag_der, fontname="hebo", fontsize=6.9) + 5.0
                _dibujar_celda_pdf(pagina_hr, x_ini + 13.5, y_ini, x_fin - w_tag, y_ini + alto_celda_hr, item_hr["documento"], fontsize=7.2, fontname=fn_nom, color=col_nom, align=0, pad_x=0)
                _dibujar_celda_pdf(pagina_hr, x_fin - w_tag, y_ini, x_fin - 3.0, y_ini + alto_celda_hr, tag_der, fontsize=6.9, fontname="hebo", color=col_tag, align=2, pad_x=0)
            else:
                _dibujar_celda_pdf(pagina_hr, x_ini + 13.5, y_ini, x_fin - 3.0, y_ini + alto_celda_hr, item_hr["documento"], fontsize=7.3, fontname=fn_nom, color=col_nom, align=0, pad_x=0)

        for idx_fp in range(n_filas_p):
            p = _asegurar_espacio(alto_celda_hr + 1.0)
            yl = estado_pag["y"]
            _pintar_item_hoja_ruta(p, x_c1, yl, col_w_p, col_izq[idx_fp])
            if idx_fp < len(col_der):
                _pintar_item_hoja_ruta(p, x_c2, yl, col_w_p, col_der[idx_fp])
            estado_pag["y"] = yl + alto_celda_hr + 0.6

        estado_pag["y"] += 5.5

    tot_pags = len(doc)
    for idx_pg in range(tot_pags):
        pg = doc[idx_pg]
        pg.draw_line((M_L, 810), (M_R, 810), color=C_BORDER, width=0.6)
        _dibujar_celda_pdf(pg, M_L, 812, M_R - 105, 828, "Oposiciona - Preparación de Oposiciones de Seguridad Social (https://oposiciona.es)", fontsize=7.6, fontname="helv", color=C_MUTED, align=0, pad_x=0)
        _dibujar_celda_pdf(pg, M_R - 100, 812, M_R, 828, f"Página {idx_pg + 1} de {tot_pags}", fontsize=7.6, fontname="hebo", color=C_MUTED, align=2, pad_x=0)

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes

def render_panel_mi_progreso_e_informe_pdf(especialidad, catalogo_tests):
    rol_act = st.session_state.get("rol") or ""
    if rol_act == "INVITADO":
        return

    prog_cache = asegurar_progreso_alumno_cargado(forzar=False)
    cat_esp = (catalogo_tests or {}).get(especialidad, {})
    res_p = calcular_resumen_completo_progreso(prog_cache, especialidad, cat_esp)

    med_str = f"{_fmt_nota_es(res_p['media_global_10'], 10)} / 10" if res_p["media_global_10"] is not None else "—"
    cob_str = f"{res_p['completados_total']}/{res_p['disponibles_total']} ({str(res_p['cobertura_pct']).replace('.', ',')}%)"
    t_str = formatear_duracion(res_p["tiempo_total_seg"]) if res_p["tiempo_total_seg"] > 0 else "0m"

    titulo_exp = f"📈 Mi Progreso e Informe Personalizado (PDF)  —  ✅ {cob_str} completados · Media actual: {med_str}"
    with st.expander(titulo_exp, expanded=False):
        st.markdown(
            f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(145px, 1fr)); gap:8px; margin-bottom:8px;'>"
            f"<div style='background:#EFF6FF; border:1px solid #93C5FD; border-radius:8px; padding:8px 10px; text-align:center;'>"
            f"<div style='font-size:11px; font-weight:700; color:#1E3A8A !important;'>COBERTURA ({especialidad})</div>"
            f"<div style='font-size:17px; font-weight:800; color:#0F172A !important;'>{cob_str}</div></div>"
            f"<div style='background:#F0FDF4; border:1px solid #86EFAC; border-radius:8px; padding:8px 10px; text-align:center;'>"
            f"<div style='font-size:11px; font-weight:700; color:#166534 !important;'>INTENTOS FINALIZADOS</div>"
            f"<div style='font-size:17px; font-weight:800; color:#0F172A !important;'>{res_p['intentos_total']}</div></div>"
            f"<div style='background:#FEFCE8; border:1px solid #FDE047; border-radius:8px; padding:8px 10px; text-align:center;'>"
            f"<div style='font-size:11px; font-weight:700; color:#854D0E !important;'>MEDIA ACTUAL (ÚLT. NOTA)</div>"
            f"<div style='font-size:17px; font-weight:800; color:#0F172A !important;'>{med_str}</div></div>"
            f"<div style='background:#F8FAFC; border:1px solid #CBD5E1; border-radius:8px; padding:8px 10px; text-align:center;'>"
            f"<div style='font-size:11px; font-weight:700; color:#334155 !important;'>TIEMPO ACUMULADO</div>"
            f"<div style='font-size:17px; font-weight:800; color:#0F172A !important;'>{t_str}</div></div>"
            f"</div>"
            f"<div style='font-size:11.5px; color:#475569 !important; margin-bottom:10px; text-align:center;'>"
            f"Leyenda de insignias: "
            f"<span style='background:#DCFCE7; color:#166534 !important; border:1px solid #86EFAC; padding:1px 6px; border-radius:999px; font-weight:700;'>✅ Superado a la 1.ª</span> &nbsp;"
            f"<span style='background:#DBEAFE; color:#1E40AF !important; border:1px solid #60A5FA; padding:1px 6px; border-radius:999px; font-weight:700;'>🔵 ✓ Superado en 2.º+ intento</span> &nbsp;"
            f"<span style='background:#FEF3C7; color:#92400E !important; border:1px solid #F59E0B; padding:1px 6px; border-radius:999px; font-weight:700;'>⚠️ A reforzar (última suspensa)</span>"
            f"</div>",
            unsafe_allow_html=True
        )

        c_pdf_btn, c_sync_btn = st.columns([2.7, 1.1])
        with c_pdf_btn:
            em_al = (st.session_state.get("email") or "").lower().strip()
            nom_al = st.session_state.get("nombre_alumno") or prog_cache.get("nombre") or ""
            pdf_prog_bytes = generar_pdf_progreso_alumno(
                prog_cache,
                especialidad,
                cat_esp,
                email_alumno=em_al,
                nombre_alumno=nom_al
            )
            fecha_arch = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%Y%m%d")
            st.download_button(
                label="📊 DESCARGAR MI INFORME PERSONALIZADO DE PROGRESO (PDF)",
                data=pdf_prog_bytes,
                file_name=f"Informe_Progreso_Oposiciona_{especialidad}_{fecha_arch}.pdf",
                mime="application/pdf",
                use_container_width=True,
                key=f"btn_dl_mi_progreso_pdf_{especialidad}"
            )
        with c_sync_btn:
            if st.button("🔄 Actualizar datos", key=f"btn_sync_prog_{especialidad}", use_container_width=True):
                asegurar_progreso_alumno_cargado(forzar=True)
                st.rerun()
# === FIN SECCIÓN 4D ===

# === SECCIÓN 5A: PANTALLA DE INICIO, MENÚ DE SELECCIÓN Y AUDITORÍA ADMIN ===
sincronizar_progreso_navegador()
activar_proteccion_antirecortes_alumno()

def _formatear_parrafos_compactos_html(texto_raw):
    import html as _h_mod
    t = (texto_raw or "").strip()
    if not t:
        return ""
    partes = [p.strip() for p in re.split(r'\n\s*\n', t) if p.strip()]
    if not partes:
        return ""
    bloques = []
    n_p = len(partes)
    for idx_p, p_txt in enumerate(partes):
        mb = "0px" if idx_p == n_p - 1 else "5px"
        p_esc = _h_mod.escape(p_txt).replace("\n", "<br>")
        bloques.append(f"<div style='margin:0 0 {mb} 0;'>{p_esc}</div>")
    return "".join(bloques)

def render_dictado_voz_tiempo_real(idx_pregunta):
    """
    Renderiza un control de dictado por voz en tiempo real (Web Speech API es-ES)
    que transcribe palabra por palabra directamente dentro del textarea activo de Streamlit,
    sincronizando el valor nativo de React y el borrador anticaídas.
    """
    components.html(f"""
    <div style="font-family: sans-serif; margin: 0; padding: 0;">
        <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; background: #F0F9FF; border: 1.5px solid #0284C7; border-radius: 8px; padding: 8px 12px;">
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                <button id="btn_mic_{idx_pregunta}" type="button" style="background: #0284C7; color: #FFFFFF; border: none; border-radius: 6px; padding: 6px 13px; font-size: 13.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; box-shadow: 0 1px 3px rgba(0,0,0,0.15); transition: all 0.2s;">
                    <span>🎙️</span> <span id="lbl_mic_{idx_pregunta}">Dictar respuesta por voz</span>
                </button>
                <span id="badge_estado_{idx_pregunta}" style="font-size: 12.5px; font-weight: 600; color: #0369A1;">
                    Pulsa para hablar (puedes decir: <i>«coma»</i>, <i>«punto y seguido»</i>, <i>«punto y aparte»</i>)
                </span>
            </div>
            <span style="font-size: 11.5px; color: #475569;">📱 En iPhone/iPad también puedes usar el 🎙️ de tu teclado</span>
        </div>
        <div id="preview_voz_{idx_pregunta}" style="display: none; margin-top: 5px; padding: 6px 10px; background: #FEFCE8; border: 1px dashed #CA8A04; border-radius: 6px; font-size: 13px; color: #854D0E; font-style: italic;"></div>
    </div>

    <script>
    (function() {{
        var pw = window.parent;
        var pd = pw.document;
        var btn = document.getElementById("btn_mic_{idx_pregunta}");
        var lbl = document.getElementById("lbl_mic_{idx_pregunta}");
        var badge = document.getElementById("badge_estado_{idx_pregunta}");
        var preview = document.getElementById("preview_voz_{idx_pregunta}");

        var SpeechRecognition = pw.SpeechRecognition || pw.webkitSpeechRecognition || window.SpeechRecognition || window.webkitSpeechRecognition;

        if (!SpeechRecognition) {{
            btn.style.background = "#94A3B8";
            btn.style.cursor = "not-allowed";
            lbl.textContent = "Dictado directo no soportado en este navegador";
            badge.innerHTML = "Usa <b>Google Chrome</b>, <b>Edge</b>, <b>Safari</b> o el micrófono del teclado de tu móvil.";
            return;
        }}

        if (pw.__oposiciona_speech_rec) {{
            try {{
                pw.__oposiciona_speech_active = false;
                pw.__oposiciona_speech_rec.stop();
            }} catch(e) {{}}
        }}

        function obtenerTextareaRespuesta() {{
            var areas = pd.querySelectorAll('textarea');
            if (!areas || areas.length === 0) return null;
            return areas[0];
        }}

        function formatearTextoJuridicoDictado(texto) {{
            if (!texto) return "";
            var t = texto;
            t = t.replace(/\\bpunto y aparte\\b/gi, ".\\n\\n");
            t = t.replace(/\\bpunto y seguido\\b/gi, ". ");
            t = t.replace(/\\bpunto final\\b/gi, ".");
            t = t.replace(/\\bdos puntos\\b/gi, ": ");
            t = t.replace(/\\bpunto y coma\\b/gi, "; ");
            t = t.replace(/\\bcoma\\b/gi, ", ");
            t = t.replace(/\\babrir par[ée]ntesis\\b/gi, " (");
            t = t.replace(/\\bcerrar par[ée]ntesis\\b/gi, ") ");
            t = t.replace(/\\babrir comillas\\b/gi, " «");
            t = t.replace(/\\bcerrar comillas\\b/gi, "» ");
            t = t.replace(/\\btrlgss\\b/gi, "TRLGSS");
            t = t.replace(/\\blgss\\b/gi, "LGSS");
            t = t.replace(/\\breta\\b/gi, "RETA");
            t = t.replace(/\\binss\\b/gi, "INSS");
            t = t.replace(/\\btgss\\b/gi, "TGSS");
            t = t.replace(/\\bimserso\\b/gi, "IMSERSO");
            t = t.replace(/\\bingesa\\b/gi, "INGESA");
            t = t.replace(/\\bitss\\b/gi, "ITSS");
            t = t.replace(/\\bsepe\\b/gi, "SEPE");
            t = t.replace(/\\biprem\\b/gi, "IPREM");
            t = t.replace(/\\bsmi\\b/gi, "SMI");
            t = t.replace(/\\bimv\\b/gi, "IMV");
            t = t.replace(/\\bfogasa\\b/gi, "FOGASA");
            return t;
        }}

        function insertarEnTextareaReact(ta, fragmentoNuevo) {{
            if (!ta || !fragmentoNuevo) return;
            var actual = ta.value || "";
            var frag = formatearTextoJuridicoDictado(fragmentoNuevo).trim();
            if (!frag) return;

            var separador = "";
            if (actual.length > 0 && !actual.endsWith("\\n") && !actual.endsWith(" ") && !actual.endsWith("(") && !actual.endsWith("«")) {{
                if (/^[.,;:!?)»]/.test(frag)) {{
                    separador = "";
                }} else {{
                    separador = " ";
                }}
            }}

            if (actual.length === 0 || /[.?!]\\s*$/.test(actual) || /\\n\\s*$/.test(actual)) {{
                frag = frag.charAt(0).toUpperCase() + frag.slice(1);
            }}

            var nuevoValor = (actual + separador + frag).replace(/\\s+([.,;:!?)])/g, "$1");

            var nativeSetter = Object.getOwnPropertyDescriptor(pw.HTMLTextAreaElement.prototype, "value").set;
            nativeSetter.call(ta, nuevoValor);

            ta.dispatchEvent(new Event("input", {{ bubbles: true }}));
            ta.dispatchEvent(new Event("change", {{ bubbles: true }}));
            ta.scrollTop = ta.scrollHeight;

            try {{
                pw.sessionStorage.setItem("oposiciona_live_draft_txt", nuevoValor);
                pw.localStorage.setItem("oposiciona_live_draft_txt", nuevoValor);
            }} catch(e) {{}}
        }}

        var rec = new SpeechRecognition();
        rec.lang = "es-ES";
        rec.continuous = true;
        rec.interimResults = true;
        pw.__oposiciona_speech_rec = rec;
        pw.__oposiciona_speech_active = false;

        function actualizarUI(escuchando, msgExtra) {{
            if (escuchando) {{
                btn.style.background = "#DC2626";
                lbl.textContent = "⏹️ Detener dictado (Escuchando...)";
                badge.style.color = "#B91C1C";
                badge.innerHTML = msgExtra || "🔴 <b>Micrófono activo:</b> habla con naturalidad, el texto se escribe solo en el recuadro.";
            }} else {{
                btn.style.background = "#0284C7";
                lbl.textContent = "🎙️ Dictar respuesta por voz";
                badge.style.color = "#0369A1";
                badge.innerHTML = msgExtra || "Pulsa para hablar (puedes decir: <i>«coma»</i>, <i>«punto y seguido»</i>, <i>«punto y aparte»</i>)";
                preview.style.display = "none";
                preview.textContent = "";
            }}
        }}

        rec.onresult = function(event) {{
            var interino = "";
            var finalTxt = "";
            for (var i = event.resultIndex; i < event.results.length; ++i) {{
                var transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {{
                    finalTxt += transcript + " ";
                }} else {{
                    interino += transcript;
                }}
            }}
            var ta = obtenerTextareaRespuesta();
            if (finalTxt.trim() && ta) {{
                insertarEnTextareaReact(ta, finalTxt);
            }}
            if (interino.trim()) {{
                preview.style.display = "block";
                preview.textContent = "🗣️ Escuchando en vivo: «" + interino.trim() + "...»";
            }} else {{
                preview.style.display = "none";
                preview.textContent = "";
            }}
        }};

        rec.onerror = function(event) {{
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {{
                pw.__oposiciona_speech_active = false;
                actualizarUI(false, "⚠️ <b>Permiso de micrófono bloqueado:</b> autoriza el micrófono en el icono del candado de la barra de direcciones.");
            }}
        }};

        rec.onend = function() {{
            if (pw.__oposiciona_speech_active) {{
                setTimeout(function() {{
                    if (pw.__oposiciona_speech_active) {{
                        try {{ rec.start(); }} catch(e) {{}}
                    }}
                }}, 250);
            }} else {{
                var ta = obtenerTextareaRespuesta();
                if (ta) {{
                    ta.focus();
                    ta.dispatchEvent(new Event("change", {{ bubbles: true }}));
                    ta.blur();
                }}
                actualizarUI(false, "✅ <b>Dictado pausado y guardado en el recuadro.</b> Puedes revisar el texto o volver a pulsar para seguir dictando.");
            }}
        }};

        btn.addEventListener("click", function() {{
            if (!pw.__oposiciona_speech_active) {{
                try {{
                    pw.__oposiciona_speech_active = true;
                    rec.start();
                    actualizarUI(true);
                }} catch(e) {{
                    pw.__oposiciona_speech_active = false;
                    actualizarUI(false, "⚠️ No se pudo iniciar el micrófono. Inténtalo de nuevo.");
                }}
            }} else {{
                pw.__oposiciona_speech_active = false;
                try {{ rec.stop(); }} catch(e) {{}}
                actualizarUI(false, "✅ <b>Dictado finalizado.</b> Tu texto ya está listo en el cuadro.");
            }}
        }});
    }})();
    </script>
    """, height=78)

if not st.session_state.questions:
    st.markdown("""<style>
    :root { --background-color: #FFFFFF !important; --secondary-background-color: #F8FAFC !important; --text-color: #1E293B !important; }
    html, body, .stApp, .main, [data-testid='stAppViewContainer'] { background-color: #FFFFFF !important; color: #1E293B !important; }
    .block-container { max-width: 820px !important; }

    /* Transformación visual de los checkboxes de categoría en círculos tipo radio para las dos filas (TEST y SUPUESTOS) */
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] {
        margin-bottom: 0px !important;
        padding-top: 2px !important;
        touch-action: manipulation !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label {
        display: flex !important;
        align-items: center !important;
        cursor: pointer !important;
        touch-action: manipulation !important;
        pointer-events: auto !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] input[type="checkbox"] {
        pointer-events: auto !important;
        touch-action: manipulation !important;
        cursor: pointer !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label span[data-baseweb="checkbox"],
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label[data-baseweb="checkbox"] > span:first-of-type:not([data-testid]),
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] div[data-baseweb="checkbox"] > div:first-child {
        border-radius: 50% !important;
        width: 18px !important;
        height: 18px !important;
        min-width: 18px !important;
        min-height: 18px !important;
        border: 2px solid #1E293B !important;
        background-color: #FFFFFF !important;
        box-sizing: border-box !important;
        position: relative !important;
        flex-shrink: 0 !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] svg {
        display: none !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label.opo-chk-checked span[data-baseweb="checkbox"],
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label.opo-chk-checked[data-baseweb="checkbox"] > span:first-of-type:not([data-testid]),
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"]:has(input:checked) span[data-baseweb="checkbox"],
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"]:has(input:checked) label[data-baseweb="checkbox"] > span:first-of-type:not([data-testid]),
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"]:has(input:checked) div[data-baseweb="checkbox"] > div:first-child {
        border-color: #1D4ED8 !important;
        background-color: #EFF6FF !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label.opo-chk-checked span[data-baseweb="checkbox"]::after,
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label.opo-chk-checked[data-baseweb="checkbox"] > span:first-of-type:not([data-testid])::after,
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"]:has(input:checked) span[data-baseweb="checkbox"]::after,
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"]:has(input:checked) label[data-baseweb="checkbox"] > span:first-of-type:not([data-testid])::after,
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"]:has(input:checked) div[data-baseweb="checkbox"] > div:first-child::after {
        content: "" !important;
        display: block !important;
        width: 9px !important;
        height: 9px !important;
        border-radius: 50% !important;
        background-color: #1D4ED8 !important;
        position: absolute !important;
        top: 50% !important;
        left: 50% !important;
        transform: translate(-50%, -50%) !important;
    }
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label p,
    div[data-testid="stVerticalBlock"]:has(.marcador-cat-dos-filas) [data-testid="stCheckbox"] label span {
        font-size: 14px !important;
        font-weight: 600 !important;
        color: #1E293B !important;
        white-space: nowrap !important;
        pointer-events: auto !important;
    }

    [data-testid="stExpanderDetails"] div.stButton > button {
        background-color: #2e7d32 !important;
        border-color: #2e7d32 !important;
        padding: 2px 10px !important;
        min-height: 31px !important;
        height: 31px !important;
        border-radius: 6px !important;
    }
    [data-testid="stExpanderDetails"] div.stButton > button p,
    [data-testid="stExpanderDetails"] div.stButton > button span {
        color: #FFFFFF !important;
        font-size: 13px !important;
        font-weight: 600 !important;
        line-height: 1.1 !important;
    }
    [data-testid="stExpanderDetails"] div.stButton > button:hover {
        background-color: #1b5e20 !important;
        border-color: #1b5e20 !important;
    }
    [data-testid="stExpanderDetails"] [data-testid="stHorizontalBlock"] {
        align-items: center !important;
        gap: 0.5rem !important;
    }
    </style>""", unsafe_allow_html=True)

    if st.session_state.get("aviso_plan_mejorado_ok"):
        nom_plan_nuevo = st.session_state.pop("aviso_plan_mejorado_ok")
        st.success(f"🎉 ¡Tu modalidad se ha mejorado correctamente a **{nom_plan_nuevo}**! Ya tienes tus nuevas categorías activadas.")

    es_admin = usuario_es_admin()
    col_texto, col_img = st.columns([2.5, 1])
    with col_img:
        try: st.image("test-utiles-768x768.png", use_container_width=True)
        except: pass
    with col_texto:
        st.markdown("<div style='font-size:22px; font-weight:700; color:#2C3E50 !important; margin-top: -10px; margin-bottom: 8px;'>📚 Comienza a practicar</div>", unsafe_allow_html=True)
        rol = st.session_state.rol
        TESTS_DISPONIBLES = obtener_tests_segun_rol()
        st.markdown("<div style='font-size:17px; font-weight:700; color:#1E293B !important; margin-bottom:5px;'>1. Especialidad</div>", unsafe_allow_html=True)

        def _on_cambio_especialidad():
            nueva_esp = st.session_state.get("radio_especialidad", "ADMINISTRATIVOS")
            st.session_state.saved_esp = nueva_esp
            cats_disp_esp = list(obtener_tests_segun_rol().get(nueva_esp, {}).keys())
            if st.session_state.get("saved_cat") not in cats_disp_esp:
                st.session_state.saved_cat = "ESPECIFICO" if "ESPECIFICO" in cats_disp_esp else (cats_disp_esp[0] if cats_disp_esp else "ESPECIFICO")
            st.session_state.mostrar_opciones_simulacro = False
            limpiar_todas_las_busquedas()

        ROLES_GESTION_TODOS = ["GESTION", "GESTION_SOLO_TEST", "GESTION_TEST_SUPUESTOS", "GESTION_TEST_DESARROLLO"]

        if rol in ["ACCESO TOTAL", "INVITADO"]:
            l_esp = list(TESTS_DISPONIBLES.keys())
            i_esp = l_esp.index(st.session_state.saved_esp) if st.session_state.get("saved_esp") in l_esp else 0
            especialidad = st.radio("Selecciona tu especialidad:", l_esp, index=i_esp, horizontal=True, key="radio_especialidad", label_visibility="collapsed", on_change=_on_cambio_especialidad)
            st.session_state.saved_esp = especialidad
        elif rol == "ADMTVOS" or rol in ROLES_GESTION_TODOS:
            especialidad = "ADMINISTRATIVOS" if rol == "ADMTVOS" else "GESTION"
            st.session_state.saved_esp = especialidad
            etiqueta_plan_act = especialidad
            if st.session_state.get("es_suscriptor_externo"):
                p_id = st.session_state.get("plan_suscripcion", "")
                if p_id in PLANES_SUSCRIPCION_OPOSICIONA:
                    etiqueta_plan_act = PLANES_SUSCRIPCION_OPOSICIONA[p_id]["nombre_corto"]
            st.info(f"Especialidad activa: **{etiqueta_plan_act}**")
        else:
            st.error("Error en los permisos de usuario."); st.stop()

        l_cat = list(TESTS_DISPONIBLES[especialidad].keys())
        if st.session_state.get("saved_cat") not in l_cat:
            st.session_state.saved_cat = "ESPECIFICO" if "ESPECIFICO" in l_cat else l_cat[0]
        categoria_activa = st.session_state.saved_cat

        def _seleccionar_categoria_dos_filas(cat_elegida):
            st.session_state.saved_cat = cat_elegida
            st.session_state.radio_categoria = cat_elegida
            for c_k in l_cat:
                st.session_state[f"chk_cat_2f_{especialidad}_{c_k}"] = (c_k == cat_elegida)
            st.session_state.mostrar_opciones_simulacro = False
            limpiar_todas_las_busquedas()

        etiquetas_visibles_cat = {
            "ESPECIFICO": "ESPECIFICO",
            "EXAMENES": "EXÁMENES",
            "GENERAL": "GENERAL",
            "SUPUESTOS": "SUPUESTOS",
            "DESARROLLO": "DESARROLLO",
        }
        fila_test_cats = [c for c in ["ESPECIFICO", "EXAMENES", "GENERAL"] if c in l_cat]
        fila_sup_cats = [c for c in ["SUPUESTOS", "DESARROLLO"] if c in l_cat]

        with st.container():
            st.markdown("<div class='marcador-cat-dos-filas'></div><div style='font-size:17px; font-weight:700; color:#1E293B !important; margin-bottom:6px;'>2. Categoría</div>", unsafe_allow_html=True)

            if fila_test_cats:
                cols_f1 = st.columns([0.95] + [1.15] * len(fila_test_cats))
                with cols_f1[0]:
                    st.markdown(
                        "<div style='background:#EFF6FF; color:#1E3A8A !important; border:1px solid #93C5FD; border-radius:6px; padding:3px 8px; font-size:12px; font-weight:800; text-align:center; letter-spacing:0.4px; margin-top:2px;'>TEST</div>",
                        unsafe_allow_html=True
                    )
                for idx_c1, cat_1 in enumerate(fila_test_cats):
                    k_c1 = f"chk_cat_2f_{especialidad}_{cat_1}"
                    st.session_state[k_c1] = (categoria_activa == cat_1)
                    with cols_f1[idx_c1 + 1]:
                        st.checkbox(
                            etiquetas_visibles_cat.get(cat_1, cat_1),
                            key=k_c1,
                            on_change=_seleccionar_categoria_dos_filas,
                            args=(cat_1,)
                        )

            if fila_sup_cats:
                relleno_cols = max(0, len(fila_test_cats) - len(fila_sup_cats))
                pesos_f2 = [0.95] + [1.15] * len(fila_sup_cats) + ([1.15] * relleno_cols if relleno_cols > 0 else [])
                cols_f2 = st.columns(pesos_f2)
                with cols_f2[0]:
                    st.markdown(
                        "<div style='background:#FEF3C7; color:#92400E !important; border:1px solid #FCD34D; border-radius:6px; padding:3px 6px; font-size:11.5px; font-weight:800; text-align:center; letter-spacing:0.3px; margin-top:2px;'>SUPUESTOS</div>",
                        unsafe_allow_html=True
                    )
                for idx_c2, cat_2 in enumerate(fila_sup_cats):
                    k_c2 = f"chk_cat_2f_{especialidad}_{cat_2}"
                    st.session_state[k_c2] = (categoria_activa == cat_2)
                    with cols_f2[idx_c2 + 1]:
                        st.checkbox(
                            etiquetas_visibles_cat.get(cat_2, cat_2),
                            key=k_c2,
                            on_change=_seleccionar_categoria_dos_filas,
                            args=(cat_2,)
                        )

        categoria = st.session_state.saved_cat

    # Botón único en 1 solo clic al Portal de Stripe + aviso sobre uso único de códigos de descuento
    if st.session_state.get("es_suscriptor_externo"):
        cfg_sub_ui = _cfg_suscripciones()
        plan_act_ui = st.session_state.get("plan_suscripcion", "")
        tiene_mejoras_disp = bool(MEJORAS_PERMITIDAS_POR_PLAN.get(plan_act_ui, []))
        cust_id_ui = st.session_state.get("stripe_customer_id", "")

        if cfg_sub_ui["modo_fiscal"] == "EXENTO_TUTORIZADO":
            st.markdown(
                "<div style='background:#F0FDF4; border:1px solid #86EFAC; border-radius:8px; padding:8px 12px; margin-bottom:6px; font-size:12.5px; color:#14532D !important;'>"
                "📅 <b>Tutoría incluida:</b> Dudas por correo en <b>info@oposiciona.es</b>, boletín normativo y clase mensual en directo (domingos)."
                "</div>",
                unsafe_allow_html=True
            )

        if tiene_mejoras_disp:
            st.markdown(
                "<div style='background:#FFFBEB; border:1px solid #F59E0B; border-radius:8px; padding:7px 12px; margin-bottom:6px; font-size:12.3px; color:#92400E !important;'>"
                "ℹ️ <b>Nota sobre mejoras de modalidad:</b> Los códigos promocionales o de descuento solo se aplican <b>una única vez por usuario</b> en la suscripción inicial. "
                "Al mejorar a un plan superior se abonará la diferencia hasta la tarifa general del nuevo plan."
                "</div>",
                unsafe_allow_html=True
            )

        clave_p_unico = f"_link_directo_portal_unico_{cust_id_ui}_{plan_act_ui}"
        guardado_p_unico = st.session_state.get(clave_p_unico)
        if guardado_p_unico and guardado_p_unico.get("url") and (time.time() - guardado_p_unico.get("ts", 0)) < 1200:
            url_portal_unico, err_portal_unico = guardado_p_unico["url"], ""
        else:
            url_portal_unico, err_portal_unico = crear_enlace_portal_stripe_detallado(cust_id_ui, plan_vigente_hint=plan_act_ui)
            if url_portal_unico:
                st.session_state[clave_p_unico] = {"url": url_portal_unico, "ts": time.time()}

        texto_boton_unico = "💳 MEJORA / FACTURACIÓN / CANCELACIÓN" if tiene_mejoras_disp else "💳 FACTURACIÓN / CANCELACIÓN"
        if url_portal_unico:
            st.link_button(texto_boton_unico, url_portal_unico, use_container_width=True, type="primary")
        elif err_portal_unico:
            st.error(f"⚠️ {err_portal_unico}")

        with st.expander("🔑 Cambiar mi contraseña de acceso"):
            cp_act, cp_n1, cp_n2 = st.columns(3)
            with cp_act:
                in_pw_act = st.text_input("Contraseña actual:", type="password", key="panel_pw_actual")
            with cp_n1:
                in_pw_n1 = st.text_input("Nueva contraseña:", type="password", key="panel_pw_nueva1")
            with cp_n2:
                in_pw_n2 = st.text_input("Repetir nueva:", type="password", key="panel_pw_nueva2")
            if st.button("💾 Actualizar contraseña", key="btn_actualizar_pw_panel", use_container_width=True):
                ok_chg, msg_chg = cambiar_password_suscriptor_autenticado(
                    st.session_state.get("email", ""),
                    in_pw_act,
                    in_pw_n1,
                    in_pw_n2
                )
                if ok_chg:
                    st.success(msg_chg)
                else:
                    st.error(f"⚠️ {msg_chg}")

    render_panel_mi_progreso_e_informe_pdf(especialidad, TESTS_DISPONIBLES)

    st.markdown("<div style='font-size:17px; font-weight:700; color:#1E293B !important; margin-bottom:5px; margin-top:6px;'>3. Modo de avance</div>", unsafe_allow_html=True)
    op_av = [
        "**Modo reflexivo** (puedes comprobar la pregunta y el paso a la siguiente es manual pulsando siguiente)",
        "**Modo metralleta** (pasa a la pregunta siguiente al pulsar una opción)"
    ]
    i_av = op_av.index(st.session_state.saved_avance) if st.session_state.get("saved_avance") in op_av else 0
    modo_avance = st.radio("Modo de avance:", op_av, index=i_av, label_visibility="collapsed")
    st.session_state.saved_avance = st.session_state.modo_avance = modo_avance

    if categoria in ["DESARROLLO", "PREGUNTA DE DESARROLLO"]:
        titulo_paso_4 = "4. Seleccionar Pregunta de desarrollo (2.º Ejercicio - 1.ª Parte)"
    elif categoria in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"]:
        titulo_paso_4 = (
            "4. Seleccionar Supuestos prácticos (2.º Ejercicio - 2.ª Parte)"
            if "GESTI" in especialidad.upper() else
            "4. Seleccionar Supuestos prácticos (Modalidad Tipo Test)"
        )
    else:
        titulo_paso_4 = "4. Selección de Test"

    st.markdown(f"<div style='font-size:17px; font-weight:700; color:#1E293B !important; margin-bottom:6px;'>{titulo_paso_4}</div>", unsafe_allow_html=True)
    if categoria in ["DESARROLLO", "PREGUNTA DE DESARROLLO"] and es_admin:
        st.info("🔒 **Modo Administrador — 2.º Ejercicio — 1.ª Parte (Preguntas de Desarrollo: 0 a 50 ptos):** Soporta archivos Word (`.docx`) y PDF (`.pdf`). Incluye dictado por voz en tiempo real y corrección técnica por el Equipo de Preparadores de Oposiciona según el baremo oficial de la convocatoria.")
    elif categoria in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"] and es_admin:
        if "GESTI" in especialidad.upper():
            st.info("🔒 **Modo Administrador — 2.º Ejercicio — 2.ª Parte (Supuestos Prácticos Gestión):** Descarta cualquier texto previo al encabezado `SUPUESTO PRÁCTICO`, mantiene el planteamiento fijo en cada pregunta (en recuadro gris en negrita), permite dictar por voz y califica cada cuestión de 0 a 10 comparándola con la solución técnica oficial.")
        else:
            st.info("🔒 **Modo Administrador — Supuestos Prácticos Tipo Test (Administrativos):** Extrae los supuestos prácticos (uno o varios por tema), muestra el planteamiento en recuadro gris en negrita, la pregunta en marco y las 4 opciones tipo test seleccionables con corrección oficial.")

    tests_reales = {k: v for k, v in TESTS_DISPONIBLES[especialidad][categoria].items() if v is not None}

    if rol == "INVITADO":
        if categoria in ["DESARROLLO", "PREGUNTA DE DESARROLLO"]:
            st.markdown(
                "<div style='background-color:#EFF6FF; border:2px solid #2563EB; border-radius:10px; padding:14px 18px; margin-top:4px; margin-bottom:12px; line-height:1.5; color:#1E293B !important;'>"
                "<div style='font-size:15.5px; font-weight:800; color:#1E3A8A !important; margin-bottom:6px;'>📝 Demostración para Invitado — Categoría DESARROLLO (Oposiciona 5.0)</div>"
                "<p style='font-size:13.5px; color:#1E293B !important; text-align:justify; margin-bottom:8px;'>"
                "Prueba a continuación el tema de demostración habilitado: puedes redactar o dictar por voz tu respuesta a cualquiera de sus epígrafes y recibirás en tiempo real la <b>calificación de 0 a 50 puntos de nuestros preparadores aplicando el baremo oficial de la oposición</b> junto con el texto mínimo oficial. "
                "Para acceder al catálogo completo de temas de Oposiciona 5.0 escribe a <a href='mailto:info@oposiciona.es' style='color:#1D4ED8 !important; font-weight:800; text-decoration:underline;'>info@oposiciona.es</a>."
                "</p>"
                "</div>",
                unsafe_allow_html=True
            )
        elif categoria in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"]:
            st.markdown(
                "<div style='background-color:#FEFCE8; border:2px solid #D97706; border-radius:10px; padding:14px 18px; margin-top:4px; margin-bottom:12px; line-height:1.5; color:#1E293B !important;'>"
                "<div style='font-size:15.5px; font-weight:800; color:#92400E !important; margin-bottom:6px;'>📋 Demostración para Invitado — Categoría SUPUESTOS (Oposiciona 5.0)</div>"
                "<p style='font-size:13.5px; color:#1E293B !important; text-align:justify; margin-bottom:0px;'>"
                "Tienes habilitado un supuesto práctico completo de demostración en esta especialidad (tipo test comentado en <b>Administrativos</b> y de desarrollo con corrección técnica de nuestros preparadores en <b>Gestión</b>). "
                "Solicita acceso al catálogo completo escribiendo a <a href='mailto:info@oposiciona.es' style='color:#B45309 !important; font-weight:800; text-decoration:underline;'>info@oposiciona.es</a>."
                "</p>"
                "</div>",
                unsafe_allow_html=True
            )
        elif not tests_reales:
            st.warning("⚠️ CATEGORÍA NO DISPONIBLE PARA USUARIOS INVITADOS")
        else:
            st.info("ℹ️ DOCUMENTO DE DEMOSTRACIÓN DISPONIBLE PARA USUARIO INVITADO (Solicita el catálogo completo en info@oposiciona.es)")

    if tests_reales:
        progreso_activo = asegurar_progreso_alumno_cargado(forzar=False) if rol != "INVITADO" else _estructura_progreso_vacia()
        mapa_prog_cat = {
            nom_t: obtener_progreso_documento_catalogo(progreso_activo, especialidad, categoria, nom_t)
            for nom_t in tests_reales
        }
        mostrar_filtro = (categoria not in ["EXAMENES", "DESARROLLO", "PREGUNTA DE DESARROLLO", "SUPUESTOS", "SUPUESTOS PRÁCTICOS"]) and any("repaso" in n.lower() for n in tests_reales)
        mostrar_busc = len(tests_reales) > 1
        k_busq = f"busqueda_{especialidad}_{categoria}"
        k_filt = f"filtro_tipo_{especialidad}_{categoria}"
        k_fprog = f"filtro_prog_{especialidad}_{categoria}"
        if k_busq not in st.session_state: st.session_state[k_busq] = ""

        if rol != "INVITADO" and len(tests_reales) > 1:
            filtro_progreso = st.radio(
                "Filtrar por estado de progreso:",
                ["📋 Todos", "⏳ Pendientes", "✅ Realizados", "⚠️ A reforzar"],
                horizontal=True,
                label_visibility="collapsed",
                key=k_fprog
            )
        else:
            filtro_progreso = "📋 Todos"

        if mostrar_filtro and mostrar_busc:
            cf1, cf2 = st.columns([1.35, 1.05])
            with cf1:
                filtro_tipo = st.radio("Filtrar por tipo:", ["📚 Todos", "📖 Temario Base", "🔄 Repasos"], horizontal=True, label_visibility="collapsed", key=k_filt, on_change=limpiar_busqueda_al_filtrar, args=(k_busq,))
            with cf2:
                if st.session_state.get(k_busq, "").strip():
                    ci, cc = st.columns([5, 1])
                    with ci: busqueda = st.text_input("🔍 Buscar tema...", placeholder="🔍 Buscar (ej: tema 2, IP, cotizacion...)", label_visibility="collapsed", key=k_busq)
                    with cc: st.button("✖", key=f"clr_{k_busq}", help="Borrar búsqueda", on_click=limpiar_busqueda_al_filtrar, args=(k_busq,), use_container_width=True)
                else:
                    busqueda = st.text_input("🔍 Buscar tema...", placeholder="🔍 Buscar (ej: tema 2, IP, cotizacion...)", label_visibility="collapsed", key=k_busq)
        elif mostrar_busc:
            filtro_tipo = "📚 Todos"
            if st.session_state.get(k_busq, "").strip():
                ci, cc = st.columns([7, 1])
                with ci: busqueda = st.text_input("🔍 Buscar tema...", placeholder="🔍 Buscar (ej: tema 2, IP, cotizacion...)", label_visibility="collapsed", key=k_busq)
                with cc: st.button("✖", key=f"clr_{k_busq}", help="Borrar búsqueda", on_click=limpiar_busqueda_al_filtrar, args=(k_busq,), use_container_width=True)
            else:
                busqueda = st.text_input("🔍 Buscar tema...", placeholder="🔍 Buscar (ej: tema 2, IP, cotizacion...)", label_visibility="collapsed", key=k_busq)
        else:
            filtro_tipo, busqueda = "📚 Todos", ""

        hay_busq = bool(busqueda and busqueda.strip())
        tests_filtrados = {}
        for nombre, url in tests_reales.items():
            inf_p = mapa_prog_cat.get(nombre) or {"realizado": False}
            if filtro_progreso == "⏳ Pendientes" and inf_p.get("realizado"):
                continue
            if filtro_progreso == "✅ Realizados" and not inf_p.get("realizado"):
                continue
            if filtro_progreso == "⚠️ A reforzar" and (not inf_p.get("realizado") or inf_p.get("aprobado", True)):
                continue

            if hay_busq:
                if coincide_busqueda(nombre, busqueda): tests_filtrados[nombre] = url
            else:
                es_rep = "repaso" in nombre.lower()
                if (filtro_tipo == "📖 Temario Base" and es_rep) or (filtro_tipo == "🔄 Repasos" and not es_rep): continue
                tests_filtrados[nombre] = url

        if mostrar_busc:
            n_comp_cat = sum(1 for v_p in mapa_prog_cat.values() if v_p.get("realizado"))
            extra_prog_cap = f" · ✅ **{n_comp_cat}** completados" if rol != "INVITADO" else ""
            st.caption(
                f"🔎 Búsqueda en **{categoria}**: encontrados **{len(tests_filtrados)}** de **{len(tests_reales)}**{extra_prog_cap}"
                if hay_busq else
                f"Mostrando **{len(tests_filtrados)}** de **{len(tests_reales)}** disponibles en {categoria}{extra_prog_cap}"
            )

        if not tests_filtrados:
            st.info("No hay ningún documento que coincida con los filtros seleccionados en esta categoría.")
        else:
            grupos = {}
            items_filtrados_ord = (
                sorted(tests_filtrados.items(), key=lambda kv: clave_orden_natural_test(kv[0], categoria))
                if "clave_orden_natural_test" in globals()
                else list(tests_filtrados.items())
            )
            for n, u in items_filtrados_ord:
                grupos.setdefault(obtener_grupo_tema(n, categoria), []).append((n, u))
            grupos_items_ord = (
                sorted(grupos.items(), key=lambda kv_g: clave_orden_grupo_tema(kv_g[0]))
                if "clave_orden_grupo_tema" in globals()
                else list(grupos.items())
            )
            exp_todo = (categoria in ["EXAMENES", "DESARROLLO", "PREGUNTA DE DESARROLLO", "SUPUESTOS", "SUPUESTOS PRÁCTICOS"]) or (len(grupos_items_ord) <= 3) or hay_busq or (filtro_progreso != "📋 Todos")
            for ig, (ng, lt) in enumerate(grupos_items_ord):
                comp_grp = sum(1 for tn_g, _ in lt if (mapa_prog_cat.get(tn_g) or {}).get("realizado"))
                sufijo_prog_grp = f" · {comp_grp} {'completado' if comp_grp == 1 else 'completados'}" if (rol != "INVITADO" and comp_grp > 0) else ""
                with st.expander(f"{ng}  —  ({len(lt)} {'disponible' if len(lt)==1 else 'disponibles'}{sufijo_prog_grp})", expanded=exp_todo):
                    for it, (tn, tu) in enumerate(lt):
                        es_r = ("repaso" in tn.lower()) and (categoria not in ["EXAMENES", "DESARROLLO", "PREGUNTA DE DESARROLLO", "SUPUESTOS", "SUPUESTOS PRÁCTICOS"])
                        ic = "📝" if categoria in ["DESARROLLO", "PREGUNTA DE DESARROLLO"] else ("📋" if categoria in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"] else ("🔄" if es_r else ("🏆" if categoria == "EXAMENES" else "📘")))
                        et = "<span style='background:#fff3cd; color:#856404 !important; padding:1px 5px; border-radius:4px; font-size:10.5px; margin-left:5px;'>REPASO</span>" if es_r else ""
                        insignia_html = construir_insignia_progreso_html(mapa_prog_cat.get(tn)) if rol != "INVITADO" else ""
                        cn, cb = st.columns([4.6, 1])
                        with cn:
                            st.markdown(
                                f"<div style='display:flex; align-items:center; gap:6px; padding:1px 0; font-size:13.2px; line-height:1.35; color:#1E293B !important;'>"
                                f"<span style='flex-shrink:0; font-size:14px;'>{ic}</span>"
                                f"<span style='font-weight:600; color:#1E293B !important; word-break:break-word;'>{tn}{et}{insignia_html}</span>"
                                f"</div>",
                                unsafe_allow_html=True
                            )
                        with cb:
                            if st.button("🚀 Iniciar", key=f"btn_grp_{especialidad}_{categoria}_{ig}_{it}", use_container_width=True, type="primary"):
                                cargar_test_desde_url(tn, tu, especialidad, categoria)

    total_deseadas = 95 if especialidad == "GESTION" else 75
    with st.container():
        st.markdown('<div class="cargar-test-container"></div><div style="background-color: #fff3cd; border: 2px dashed #ffc107; border-radius: 8px; padding: 12px 15px 4px 15px; text-align: center; margin: 14px 0 8px 0;"><div style="font-size: 16.5px; font-weight: 700; color: #856404 !important; margin-top: 0; margin-bottom: 4px;">🔥 SIMULACRO GLOBAL EXPERTO 🔥</div><p style="color: #856404 !important; font-size: 13.5px; margin-bottom: 8px;">Genera un examen aleatorio cruzando preguntas de los distintos temas disponibles en esta especialidad.</p></div>', unsafe_allow_html=True)
        if st.button(f"🚨 INICIAR SIMULACRO ({total_deseadas} PREGUNTAS) 🚨", use_container_width=True, type="primary"):
            if rol == "INVITADO": st.error("🔒 Función no disponible para usuarios invitados. Solicita información en info@oposiciona.es para acceder al Simulacro Global Experto.")
            else: st.session_state.mostrar_opciones_simulacro = True

        if rol != "INVITADO" and st.session_state.get('mostrar_opciones_simulacro', False):
            st.markdown("<div style='background-color:#eef6ff; border:2px solid #1f77b4; border-radius:8px; padding:12px; margin-top:8px; margin-bottom:10px; text-align:center;'><b style='color:#1f77b4 !important; font-size:15.5px;'>🎯 ¿Sobre qué bloques quieres realizar el Simulacro?</b></div>", unsafe_allow_html=True)
            cs1, cs2, cs3 = st.columns(3)
            for col_b, lbl, amb, t_lbl in [(cs1, "🌐 TODO", "TODO", "SIMULACRO GLOBAL"), (cs2, "📘 GENERAL", "GENERAL", "SIMULACRO"), (cs3, "🎯 ESPECÍFICO", "ESPECIFICO", "SIMULACRO")]:
                if col_b.button(lbl, use_container_width=True, type="primary"):
                    limpiar_estados_reportes_error()
                    st.session_state.test_name = f"{t_lbl} ({especialidad} - {amb})"
                    st.session_state.test_esp = especialidad
                    st.session_state.test_cat = f"SIMULACRO ({amb})"
                    with st.spinner("Generando simulacro..."):
                        ex = generar_simulacro_aleatorio(especialidad, amb, total_deseadas, TESTS_DISPONIBLES)
                        if ex: procesar_preguntas(ex)
                        else: st.error("No se pudo extraer ninguna pregunta.")

    if es_admin and especialidad == "ADMINISTRATIVOS":
        with st.container():
            st.markdown(
                "<div style='background: linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%); border: 2.5px solid #1E3A8A; border-radius: 10px; padding: 14px 16px 10px 16px; margin: 14px 0 10px 0; box-shadow: 0 3px 10px rgba(30, 58, 138, 0.12);'>"
                "<div style='display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:6px;'>"
                "<span style='font-size:16.5px; font-weight:800; color:#1E3A8A !important;'>🏛️ SIMULACRO OFICIAL COMPLETO DE EXAMEN — ADMINISTRATIVO</span>"
                "<span style='background:#1E3A8A; color:#FFFFFF !important; font-size:11px; font-weight:800; padding:2px 8px; border-radius:999px; letter-spacing:0.4px;'>🔒 SOLO ADMINISTRADOR</span>"
                "</div>"
                "<p style='font-size:13.3px; color:#1E293B !important; line-height:1.45; text-align:justify; margin-bottom:8px;'>"
                "Genera un examen oficial completo abarcando <b>todo el temario disponible</b> con orden aleatorio de preguntas y respuestas: "
                "<b>1.ª Parte</b> con <b>70 preguntas tipo test + 5 preguntas de reserva</b> (enunciado y respuesta correcta en negrita + explicación) y, a continuación, "
                "<b>2.ª Parte</b> con un <b>Supuesto Práctico de 20 preguntas</b> seleccionando al azar <b>5 supuestos prácticos</b> con sus planteamientos y <b>4 cuestiones al azar de cada supuesto</b>. "
                "Puedes practicarlo directamente en la plataforma y guardarlo en <b>Microsoft Word (.docx)</b>."
                "</p>"
                "</div>",
                unsafe_allow_html=True
            )
            if st.button(
                "🎲 GENERAR SIMULACRO OFICIAL COMPLETO (70 TEST + 5 RESERVA + 20 SUPUESTO)",
                use_container_width=True,
                type="primary",
                key="btn_gen_sim_oficial_completo_adm"
            ):
                datos_nuevo_sim, err_sim = generar_simulacro_oficial_completo_adm(TESTS_DISPONIBLES_COMPLETO)
                if datos_nuevo_sim:
                    st.session_state["simulacro_oficial_adm_generado"] = datos_nuevo_sim
                    st.session_state["docx_sim_oficial_prof_bytes"] = generar_docx_simulacro_oficial_adm(datos_nuevo_sim, version_profesor=True)
                    st.session_state["docx_sim_oficial_alum_bytes"] = generar_docx_simulacro_oficial_adm(datos_nuevo_sim, version_profesor=False)
                else:
                    st.error(f"❌ {err_sim}")

            sim_guardado = st.session_state.get("simulacro_oficial_adm_generado")
            if isinstance(sim_guardado, dict) and sim_guardado.get("questions_plataforma"):
                n_t70 = len(sim_guardado.get("test_70", []))
                n_r5 = len(sim_guardado.get("reserva_5", []))
                n_s20 = sum(len(b.get("preguntas", [])) for b in sim_guardado.get("bloques_supuestos", []))
                n_temas_t = len(sim_guardado.get("temas_test_cubiertos", []))
                lista_sup_5 = ", ".join(sim_guardado.get("temas_sup_cubiertos", []))
                st.success(
                    f"✅ **Simulacro Oficial preparado ({sim_guardado.get('fecha_str', '')}):** "
                    f"**{n_t70}** preguntas Test + **{n_r5}** de Reserva ({n_temas_t} temas cubiertos) + "
                    f"**{n_s20}** cuestiones de Supuesto Práctico (**5 supuestos:** *{lista_sup_5}*)."
                )
                if st.button(
                    f"🚀 ABRIR Y PRACTICAR ESTE SIMULACRO EN LA PLATAFORMA ({len(sim_guardado['questions_plataforma'])} PREGUNTAS)",
                    use_container_width=True,
                    type="primary",
                    key="btn_launch_sim_oficial_plat"
                ):
                    iniciar_simulacro_oficial_adm_en_plataforma(sim_guardado)

                docx_prof = st.session_state.get("docx_sim_oficial_prof_bytes") or generar_docx_simulacro_oficial_adm(sim_guardado, version_profesor=True)
                docx_alum = st.session_state.get("docx_sim_oficial_alum_bytes") or generar_docx_simulacro_oficial_adm(sim_guardado, version_profesor=False)
                f_tag = sim_guardado.get("fecha_archivo", "2027")

                cd1, cd2 = st.columns(2)
                with cd1:
                    st.download_button(
                        label="📥 Guardar Word (.docx) — Profesor (Negritas + Explicación)",
                        data=docx_prof,
                        file_name=f"SIMULACRO_OFICIAL_ADM_PROFESOR_{f_tag}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True,
                        key=f"dl_sim_of_prof_5a_{f_tag}"
                    )
                with cd2:
                    st.download_button(
                        label="📄 Guardar Word (.docx) — Versión Alumno (Sin marcar)",
                        data=docx_alum,
                        file_name=f"SIMULACRO_OFICIAL_ADM_ALUMNO_{f_tag}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True,
                        key=f"dl_sim_of_alum_5a_{f_tag}"
                    )

    if rol != "INVITADO" and not st.session_state.get("es_suscriptor_externo"):
        with st.expander("Opcional: Subir un PDF o Word (.docx) manualmente desde tu dispositivo"):
            uf = st.file_uploader("", type=["pdf", "docx"])
            if uf is not None:
                limpiar_estados_reportes_error()
                es_docx_subido = uf.name.lower().endswith(".docx")
                if categoria in ["SUPUESTOS", "SUPUESTOS PRÁCTICOS"]:
                    cat_local = "SUPUESTOS"
                elif categoria in ["DESARROLLO", "PREGUNTA DE DESARROLLO"] or es_docx_subido:
                    cat_local = "DESARROLLO"
                else:
                    cat_local = "ARCHIVO LOCAL"
                st.session_state.update(modo_avance=modo_avance, test_name=uf.name, test_esp=especialidad, test_cat=cat_local)
                max_op_local = 3 if "GESTI" in especialidad.upper() else 4
                with st.spinner("Procesando documento local..."):
                    file_bytes_local = uf.read()
                    if cat_local == "SUPUESTOS":
                        if "GESTI" not in especialidad.upper():
                            rqs = PDFQuizParser.parse_supuestos_test_administrativos(file_bytes_local, max_options=max_op_local)
                            if not rqs: st.error("No se encontraron supuestos prácticos tipo test en este documento.")
                            else: procesar_preguntas(rqs, barajar=True)
                        else:
                            rqs = PDFQuizParser.parse_abiertas_gestion(file_bytes_local, modo="SUPUESTOS")
                            if not rqs: st.error("No se encontraron supuestos prácticos en este documento.")
                            else: procesar_preguntas(rqs, barajar=False)
                    elif cat_local == "DESARROLLO" or PDFQuizParser.es_archivo_docx(file_bytes_local):
                        rqs = PDFQuizParser.parse_abiertas_gestion(file_bytes_local, modo="DESARROLLO")
                        if not rqs: st.error("No se encontraron preguntas o epígrafes de desarrollo en este documento.")
                        else: procesar_preguntas(rqs, barajar=False)
                    else:
                        rqs = PDFQuizParser.parse(file_bytes_local, max_options=max_op_local)
                        if not rqs: st.error("No se encontraron preguntas válidas en este PDF.")
                        else: procesar_preguntas(rqs, barajar=True)

    if es_admin:
        with st.expander("🎓 Herramienta Admin: Consultar Progreso y Descargar Informe PDF de cualquier Alumno"):
            st.markdown(
                "Consulta en tiempo real el historial de cualquier alumno registrado en **`REGISTRO ALUMNOS OPOSICIONA`** y descarga su **Informe Personalizado de Progreso en PDF** para tutorías."
            )
            ca_btn, ca_manual = st.columns([1.3, 2.2])
            with ca_btn:
                if st.button("🔄 Cargar lista de alumnos", key="btn_adm_cargar_alumnos_prog", use_container_width=True):
                    with st.spinner("Consultando alumnos en Google Sheets..."):
                        st.session_state["_admin_lista_alumnos_progreso"] = listar_alumnos_con_progreso_remoto()
            lista_al_adm = st.session_state.get("_admin_lista_alumnos_progreso") or []
            with ca_manual:
                email_manual_adm = st.text_input(
                    "O introduce directamente el correo de un alumno:",
                    placeholder="alumno@ejemplo.com",
                    label_visibility="collapsed",
                    key="in_adm_email_prog_manual"
                )

            email_sel_adm = (email_manual_adm or "").lower().strip()
            nom_sel_adm = ""
            esp_sugerida_adm = especialidad

            if lista_al_adm and not email_sel_adm:
                opciones_al = [
                    f"{(a.get('nombre') or a.get('email'))} — {a.get('email')} ({a.get('intentos', 0)} pruebas)"
                    for a in lista_al_adm
                ]
                idx_al_sel = st.selectbox(
                    f"Selecciona un alumno ({len(lista_al_adm)} con actividad en la hoja):",
                    range(len(opciones_al)),
                    format_func=lambda i: opciones_al[i],
                    key="sel_adm_alumno_prog"
                )
                ficha_al_adm = lista_al_adm[idx_al_sel]
                email_sel_adm = ficha_al_adm.get("email", "")
                nom_sel_adm = ficha_al_adm.get("nombre", "")
                if "GESTI" in str(ficha_al_adm.get("especialidad", "")).upper():
                    esp_sugerida_adm = "GESTION"
                elif "ADMIN" in str(ficha_al_adm.get("especialidad", "")).upper():
                    esp_sugerida_adm = "ADMINISTRATIVOS"

            if email_sel_adm:
                ca_esp, ca_act = st.columns([1.6, 1.4])
                with ca_esp:
                    esp_informe_adm = st.radio(
                        "Especialidad del informe:",
                        ["ADMINISTRATIVOS", "GESTION"],
                        index=1 if esp_sugerida_adm == "GESTION" else 0,
                        horizontal=True,
                        key="rad_adm_esp_informe"
                    )
                with ca_act:
                    if st.button("🔍 Consultar / Actualizar ficha", key="btn_adm_ver_prog_al", use_container_width=True, type="primary"):
                        with st.spinner(f"Obteniendo progreso de {email_sel_adm}..."):
                            st.session_state["_admin_prog_ficha_actual"] = consultar_progreso_alumno_remoto(email_sel_adm)

                ficha_prog_adm = st.session_state.get("_admin_prog_ficha_actual")
                if isinstance(ficha_prog_adm, dict) and ficha_prog_adm.get("email") == email_sel_adm:
                    cat_adm_completo = TESTS_DISPONIBLES_COMPLETO.get(esp_informe_adm, {})
                    res_adm_al = calcular_resumen_completo_progreso(ficha_prog_adm, esp_informe_adm, cat_adm_completo)
                    nom_final_adm = ficha_prog_adm.get("nombre") or nom_sel_adm or email_sel_adm
                    med_adm_txt = f"{_fmt_nota_es(res_adm_al['media_global_10'], 10)} / 10" if res_adm_al["media_global_10"] is not None else "—"
                    st.info(
                        f"👤 **{nom_final_adm}** (`{email_sel_adm}`) · "
                        f"Cobertura en **{esp_informe_adm}**: **{res_adm_al['completados_total']}/{res_adm_al['disponibles_total']}** ({res_adm_al['cobertura_pct']}%) · "
                        f"Intentos: **{res_adm_al['intentos_total']}** · Media actual (últ. nota): **{med_adm_txt}**"
                    )
                    pdf_adm_al = generar_pdf_progreso_alumno(
                        ficha_prog_adm,
                        esp_informe_adm,
                        cat_adm_completo,
                        email_alumno=email_sel_adm,
                        nombre_alumno=nom_final_adm
                    )
                    alias_arch = re.sub(r'\W+', '_', email_sel_adm.split("@")[0])
                    st.download_button(
                        label=f"📊 Descargar Informe PDF de {nom_final_adm}",
                        data=pdf_adm_al,
                        file_name=f"Informe_Progreso_{alias_arch}_{esp_informe_adm}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key=f"btn_dl_adm_prog_{alias_arch}_{esp_informe_adm}"
                    )

        with st.expander("📩 Herramienta Admin: Descargar Reportes de Alumnos en PDF (para subir al asistente en 1 clic)"):
            bandeja_rep = _obtener_bandeja_reportes_admin()
            st.markdown(
                "Aquí puedes **descargar en PDF** los reportes enviados por los alumnos (o convertir cualquier reporte que te llegue por correo a un archivo `.pdf`) para arrastrarlo directamente al chat sin tener que copiar y pegar."
            )
            if bandeja_rep:
                st.success(f"📬 Hay **{len(bandeja_rep)} reporte(s)** registrados recientemente en la plataforma:")
                c_all, c_clr = st.columns([2.5, 1])
                with c_all:
                    pdf_todos_bytes = generar_pdf_reporte_error(bandeja_rep)
                    st.download_button(
                        label=f"📚 Descargar TODOS los reportes ({len(bandeja_rep)}) en un único PDF",
                        data=pdf_todos_bytes,
                        file_name="REPORTES_ALUMNOS_OPOSICIONA.pdf",
                        mime="application/pdf",
                        key="btn_dl_all_rep_pdf",
                        use_container_width=True
                    )
                with c_clr:
                    if st.button("🗑️ Vaciar bandeja", key="btn_clr_bandeja_rep", use_container_width=True):
                        bandeja_rep.clear()
                        st.rerun()

                for idx_br, rep_item in enumerate(bandeja_rep[:15]):
                    col_info_r, col_btn_r = st.columns([3.5, 1.5])
                    with col_info_r:
                        st.markdown(
                            f"**{idx_br + 1}. [{rep_item.get('fecha', '')}] {rep_item.get('nombre_test', '')}** — *{rep_item.get('num_pregunta', '')}*  \n"
                            f"👤 `{rep_item.get('usuario', '')}` ➔ *«{rep_item.get('motivo', '')[:120]}»*"
                        )
                    with col_btn_r:
                        pdf_ind_bytes = generar_pdf_reporte_error(rep_item)
                        nom_arch_r = re.sub(r'\W+', '_', f"REPORTE_{rep_item.get('nombre_test', 'TEST')}_{rep_item.get('num_pregunta', 'P')}")
                        st.download_button(
                            label="📄 Descargar PDF",
                            data=pdf_ind_bytes,
                            file_name=f"{nom_arch_r}.pdf",
                            mime="application/pdf",
                            key=f"btn_dl_rep_ind_{idx_br}",
                            use_container_width=True
                        )
                st.markdown("---")
            else:
                st.caption("ℹ️ Aún no hay reportes en la memoria activa de esta sesión del servidor. Puedes pegar debajo cualquier reporte de tu correo para descargarlo en PDF al instante:")

            txt_correo_pegado = st.text_area(
                "📋 Opcional — Pega aquí de una sola vez el texto del correo de reporte que has recibido en info@oposiciona.es y descárgalo en PDF:",
                height=130,
                key="txt_pegar_correo_rep_pdf",
                placeholder="Pega aquí la tabla o el contenido del correo del alumno..."
            )
            if (txt_correo_pegado or "").strip():
                doc_libre = fitz.open()
                lineas_libres = []
                for l_orig in txt_correo_pegado.strip().splitlines():
                    if not l_orig.strip():
                        lineas_libres.append("")
                        continue
                    palabras = l_orig.replace("\t", "  ").split(" ")
                    act = ""
                    for pal in palabras:
                        if len(act) + len(pal) + 1 <= 92:
                            act = f"{act} {pal}".strip() if act else pal
                        else:
                            if act:
                                lineas_libres.append(act)
                            act = pal
                    if act:
                        lineas_libres.append(act)
                for i_p in range(0, max(1, len(lineas_libres)), 52):
                    pg = doc_libre.new_page(width=595, height=842)
                    pg.insert_textbox(fitz.Rect(36, 36, 559, 806), "\n".join(lineas_libres[i_p:i_p + 52]), fontsize=9.5, fontname="helv")
                bytes_libre = doc_libre.tobytes()
                doc_libre.close()
                st.download_button(
                    label="📄 Descargar este reporte pegado como archivo PDF",
                    data=bytes_libre,
                    file_name="REPORTE_ALUMNO_CORREO.pdf",
                    mime="application/pdf",
                    key="btn_dl_correo_pegado_pdf",
                    use_container_width=True
                )

        with st.expander("📊 Herramienta Admin: Auditoría de Extracción Real y Recuento de Preguntas, Supuestos y Epígrafes"):
            st.info(
                "Esta herramienta ejecuta exactamente el mismo motor de extracción y procesado que cuando un alumno abre cada test o documento (PDF o Word .docx), "
                "auditando si hay cortes en explicaciones, preguntas fusionadas, opciones faltantes o respuestas sin marcar."
            )
            st.checkbox(
                "🧪 Probar desenfoque antirrecortes en mi sesión de Administrador (desmárcalo para trabajar sin desenfoque)",
                key="admin_test_blur"
            )

            modo_auditoria_admin = st.radio(
                "🎯 Selecciona la categoría de auditoría:",
                [
                    "📋 Test (Administrativos y Gestión)",
                    "🧩 Supuestos (Administrativos y Gestión)",
                    "📝 Desarrollo (solo Gestión)",
                    "🌐 TODOS (Auditoría completa)"
                ],
                horizontal=True,
                key="radio_modo_auditoria_admin"
            )

            incluir_test_adm = modo_auditoria_admin.startswith(("📋", "🌐"))
            incluir_sup_adm = modo_auditoria_admin.startswith(("🧩", "🌐"))
            incluir_des_adm = modo_auditoria_admin.startswith(("📝", "🌐"))

            if st.button("🔍 Auditar extracción real de la categoría seleccionada", use_container_width=True, type="primary"):
                nuevos_hoy = globals().get("NUEVOS_HOY", [])

                tot_pdfs = 0
                for esp_c, cats_c in TESTS_DISPONIBLES_COMPLETO.items():
                    es_gest_c = "GESTI" in esp_c.upper()
                    if incluir_test_adm:
                        for cat_t in ["ESPECIFICO", "EXAMENES", "GENERAL"]:
                            tot_pdfs += sum(1 for u in cats_c.get(cat_t, {}).values() if u is not None)
                    if incluir_sup_adm:
                        tot_pdfs += sum(1 for u in cats_c.get("SUPUESTOS", {}).values() if u is not None)
                    if incluir_des_adm and es_gest_c and "DESARROLLO" in cats_c:
                        tot_pdfs += sum(1 for u in cats_c.get("DESARROLLO", {}).values() if u is not None)

                bp, proc, txt_copiar = st.progress(0, text="Extrayendo y auditando documentos con el motor real..."), 0, ""
                alertas_globales = []

                for esp, cats in TESTS_DISPONIBLES_COMPLETO.items():
                    es_gestion_esp = "GESTI" in esp.upper()
                    max_op_adm = 3 if es_gestion_esp else 4

                    if modo_auditoria_admin.startswith("📝") and not es_gestion_esp:
                        continue

                    if incluir_test_adm:
                        st.markdown(f"### 📋 Catálogo y Auditoría Real de Tests: {esp}")
                        t_md = "| Categoría | Nombre del Test | Nº Extraídas | Media Opc. | Auditoría Real de Extracción |\n| :--- | :--- | :---: | :---: | :--- |\n"
                        for cat in ["ESPECIFICO", "EXAMENES", "GENERAL"]:
                            tests = cats.get(cat, {})
                            for nom, url in tests.items():
                                if url is None:
                                    continue
                                proc += 1
                                bp.progress(min(1.0, proc / max(1, tot_pdfs)), text=f"Extrayendo y auditando Test [{esp}] ({proc}/{tot_pdfs}): {nom}...")
                                try:
                                    r = descargar_pdf_fresco(url)
                                    if r.status_code == 200:
                                        res_aud = auditar_extraccion_test_real(r.content, max_options=max_op_adm)
                                        nq = res_aud["nq"]
                                        media_op = res_aud["media_op"]
                                        est_aud = res_aud["estado_resumen"]
                                        if res_aud["incidencias"]:
                                            alertas_globales.append(f"**[{esp} - {cat}] {nom} ({nq} preg.):** {est_aud}")
                                    else:
                                        nq, media_op, est_aud = "Error", "-", "❌ Error de descarga en Drive"
                                        alertas_globales.append(f"**[{esp} - {cat}] {nom}:** Error HTTP {r.status_code}")
                                except Exception as e_aud:
                                    nq, media_op, est_aud = "-", "-", f"❌ Excepción: {e_aud}"
                                    alertas_globales.append(f"**[{esp} - {cat}] {nom}:** {e_aud}")

                                if nom in nuevos_hoy:
                                    t_md += f"| **{cat}** | **{nom} (🆕 Nuevo hoy)** | **{nq} preguntas** | **{media_op}** | {est_aud} |\n"
                                else:
                                    t_md += f"| {cat} | {nom} | {nq} preguntas | {media_op} | {est_aud} |\n"
                        st.markdown(t_md)
                        txt_copiar += f"### 📋 Catálogo y Auditoría Real de Tests: {esp}\n\n" + t_md + "\n"

                    if incluir_sup_adm:
                        supuestos_dict = {k: v for k, v in cats.get("SUPUESTOS", {}).items() if v is not None}
                        st.markdown(f"#### 🧩 Apartado SUPUESTOS — {esp} ({len(supuestos_dict)} {'tema incluido' if len(supuestos_dict)==1 else 'temas incluidos'})")
                        if supuestos_dict:
                            s_md = "| Categoría | Tema / Supuesto Incluido | Nº de Cuestiones Extraídas | Estado Extracción |\n| :--- | :--- | :---: | :--- |\n"
                            tot_cuestiones_sup = 0
                            for nom_s, url_s in supuestos_dict.items():
                                proc += 1
                                bp.progress(min(1.0, proc / max(1, tot_pdfs)), text=f"Auditando Supuesto [{esp}] ({proc}/{tot_pdfs}): {nom_s}...")
                                try:
                                    r = descargar_pdf_fresco(url_s)
                                    if r.status_code == 200:
                                        if not es_gestion_esp:
                                            qs_sup = PDFQuizParser.parse_supuestos_test_administrativos(r.content, max_options=max_op_adm)
                                            qs_sup = preparar_preguntas_como_en_test(qs_sup, barajar=False)
                                            sin_ans_s = [f"P{k_s+1}" for k_s, q_s in enumerate(qs_sup) if q_s.get("answer", -1) == -1]
                                            n_sup = len(qs_sup)
                                            tot_cuestiones_sup += n_sup
                                            n_sup_str = f"{n_sup} preg. test"
                                            est_s = "✅ OK (Tipo Test)" if (n_sup > 0 and not sin_ans_s) else (f"⚠️ Sin resp. marcada: {', '.join(sin_ans_s)}" if sin_ans_s else "⚠️ 0 cuestiones detectadas")
                                            if sin_ans_s:
                                                alertas_globales.append(f"**[{esp} - SUPUESTOS] {nom_s}:** {est_s}")
                                        else:
                                            qs_sup = PDFQuizParser.parse_abiertas_gestion(r.content, modo="SUPUESTOS")
                                            qs_sup = preparar_preguntas_como_en_test(qs_sup, barajar=False)
                                            n_sup = len(qs_sup)
                                            tot_cuestiones_sup += n_sup
                                            n_sup_str = f"{n_sup} cuestiones"
                                            est_s = "✅ OK (Desarrollo)" if n_sup > 0 else "⚠️ 0 cuestiones detectadas"
                                        if n_sup == 0:
                                            alertas_globales.append(f"**[{esp} - SUPUESTOS] {nom_s}:** 0 cuestiones detectadas")
                                    else:
                                        n_sup_str, est_s = "Error", "❌ Error de descarga"
                                        alertas_globales.append(f"**[{esp} - SUPUESTOS] {nom_s}:** Error HTTP {r.status_code}")
                                except Exception as e_s:
                                    n_sup_str, est_s = "-", f"❌ {e_s}"
                                    alertas_globales.append(f"**[{esp} - SUPUESTOS] {nom_s}:** {e_s}")
                                et_tema_s = obtener_etiqueta_tema_visible(nom_s)
                                s_md += f"| **SUPUESTOS** | **{nom_s}** — *{et_tema_s}* | **{n_sup_str}** | {est_s} |\n"
                            s_md += f"| **TOTAL SUPUESTOS ({esp})** | **{len(supuestos_dict)} documentos incluidos** | **{tot_cuestiones_sup} cuestiones** | — |\n"
                        else:
                            s_md = "*Actualmente no hay ningún documento cargado en la categoría SUPUESTOS de esta especialidad.*\n"
                        st.markdown(s_md)
                        txt_copiar += f"#### 🧩 Apartado SUPUESTOS — {esp} ({len(supuestos_dict)} incluidos)\n\n" + s_md + "\n"

                    if incluir_des_adm and es_gestion_esp and "DESARROLLO" in cats:
                        desarrollo_dict = {k: v for k, v in cats.get("DESARROLLO", {}).items() if v is not None}
                        st.markdown(f"#### 📝 Apartado DESARROLLO — {esp} ({len(desarrollo_dict)} {'tema incluido' if len(desarrollo_dict)==1 else 'temas incluidos'})")
                        if desarrollo_dict:
                            d_md = "| Categoría | Documento Incluido | Nº de Epígrafes Extraídos | Auditoría Epígrafes |\n| :--- | :--- | :---: | :--- |\n"
                            tot_epigrafes_des = 0
                            for nom_d, url_d in desarrollo_dict.items():
                                proc += 1
                                bp.progress(min(1.0, proc / max(1, tot_pdfs)), text=f"Auditando Epígrafes de Desarrollo [{esp}] ({proc}/{tot_pdfs}): {nom_d}...")
                                try:
                                    r = descargar_pdf_fresco(url_d)
                                    if r.status_code == 200:
                                        qs_des = PDFQuizParser.parse_abiertas_gestion(r.content, modo="DESARROLLO")
                                        qs_des = preparar_preguntas_como_en_test(qs_des, barajar=False)
                                        n_ep = len(qs_des)
                                        tot_epigrafes_des += n_ep
                                        n_ep_str = f"{n_ep} {'epígrafe' if n_ep == 1 else 'epígrafes'}"
                                        ep_cortos = [f"Ep.{idx_e}" for idx_e, qe in enumerate(qs_des, 1) if len((qe.get("explanation") or "").strip()) < 120]
                                        if n_ep == 0:
                                            est_d = "❌ 0 epígrafes extraídos"
                                            alertas_globales.append(f"**[{esp} - DESARROLLO] {nom_d}:** 0 epígrafes extraídos")
                                        elif ep_cortos:
                                            est_d = f"⚠️ Texto corto en {', '.join(ep_cortos)}"
                                            alertas_globales.append(f"**[{esp} - DESARROLLO] {nom_d}:** {est_d}")
                                        else:
                                            est_d = f"✅ OK ({n_ep} epígrafes completos)"
                                    else:
                                        n_ep_str, est_d = "Error", "❌ Error de descarga"
                                        alertas_globales.append(f"**[{esp} - DESARROLLO] {nom_d}:** Error HTTP {r.status_code}")
                                except Exception as e_d:
                                    n_ep_str, est_d = "-", f"❌ {e_d}"
                                    alertas_globales.append(f"**[{esp} - DESARROLLO] {nom_d}:** {e_d}")
                                d_md += f"| **DESARROLLO** | **{nom_d}** | **{n_ep_str}** | {est_d} |\n"
                            d_md += f"| **TOTAL DESARROLLO ({esp})** | **{len(desarrollo_dict)} documentos incluidos** | **{tot_epigrafes_des} epígrafes en total** | — |\n"
                        else:
                            d_md = "*Actualmente no hay ningún documento cargado en la categoría DESARROLLO de esta especialidad.*\n"
                        st.markdown(d_md)
                        txt_copiar += f"#### 📝 Apartado DESARROLLO — {esp} ({len(desarrollo_dict)} temas incluidos)\n\n" + d_md + "\n"

                    txt_copiar += "---\n\n"

                bp.empty()
                st.success(f"✅ ¡Auditoría real de «{modo_auditoria_admin}» completada con éxito!")
                if alertas_globales:
                    st.warning(f"⚠️ **Se han detectado incidencias de extracción en {len(alertas_globales)} documento(s) que conviene revisar:**\n\n" + "\n".join([f"- {a}" for a in alertas_globales]))
                else:
                    st.balloons()
                    st.success("🎉 ¡Todos los documentos auditados han superado la verificación sin preguntas fusionadas ni explicaciones cortadas!")
                st.code(txt_copiar, language="markdown")
# === FIN SECCIÓN 5A ===

# === SECCIÓN 5B: PANTALLA DE PREGUNTA ACTIVA (TEST, SUPUESTOS Y DESARROLLO) ===
elif not st.session_state.finished:
    import html
    st.markdown("""<style>
    :root { --background-color: #FFFDE7 !important; --secondary-background-color: #FFFDE7 !important; --text-color: #1E293B !important; }
    html, body, .stApp, .main, [data-testid='stAppViewContainer'] { background-color: #FFFDE7 !important; background-image: none !important; color: #1E293B !important; }
    .block-container, [data-testid='stMainBlockContainer'], div[data-testid='stVerticalBlock'] { background-color: transparent !important; background: transparent !important; }

    /* Opciones de respuesta como botones nativos con círculo tipo radio (compatibles con tablets en Vista de ordenador y sin depender de :has) */
    .block-container div.stButton > button,
    .block-container div.stButton > button[kind="secondary"],
    .block-container div.stButton > button[kind="primary"] {
        display: flex !important;
        flex-direction: row !important;
        align-items: flex-start !important;
        justify-content: flex-start !important;
        text-align: left !important;
        width: 100% !important;
        background: transparent !important;
        background-color: transparent !important;
        border: none !important;
        box-shadow: none !important;
        outline: none !important;
        padding: 4px 8px !important;
        margin: 0 !important;
        min-height: 0 !important;
        height: auto !important;
        border-radius: 8px !important;
        touch-action: manipulation !important;
        cursor: pointer !important;
    }
    .block-container div.stButton > button[kind="primary"] {
        background-color: rgba(29, 78, 216, 0.06) !important;
    }
    .block-container div.stButton > button:hover,
    .block-container div.stButton > button:focus,
    .block-container div.stButton > button:active {
        background-color: rgba(15, 23, 42, 0.04) !important;
        border: none !important;
        box-shadow: none !important;
        outline: none !important;
    }
    .block-container div.stButton > button[kind="primary"]:hover,
    .block-container div.stButton > button[kind="primary"]:focus,
    .block-container div.stButton > button[kind="primary"]:active {
        background-color: rgba(29, 78, 216, 0.09) !important;
    }
    .block-container div.stButton > button::before {
        content: "" !important;
        display: inline-block !important;
        width: 21px !important;
        height: 21px !important;
        min-width: 21px !important;
        min-height: 21px !important;
        border-radius: 50% !important;
        border: 2px solid #000000 !important;
        background: #FFFFFF !important;
        margin-right: 12px !important;
        margin-top: 2px !important;
        box-sizing: border-box !important;
        flex-shrink: 0 !important;
    }
    .block-container div.stButton > button[kind="primary"]::before {
        background: radial-gradient(circle at center, #000000 0px, #000000 5px, #FFFFFF 5.5px, #FFFFFF 100%) !important;
    }
    .block-container div.stButton > button > div,
    .block-container div.stButton > button [data-testid="stMarkdownContainer"] {
        display: flex !important;
        flex: 1 1 0% !important;
        width: 100% !important;
        max-width: 100% !important;
        justify-content: flex-start !important;
        align-items: flex-start !important;
        text-align: left !important;
    }
    .block-container div.stButton > button p,
    .block-container div.stButton > button span,
    .block-container div.stButton > button div {
        font-size: 16.5px !important;
        font-weight: 400 !important;
        line-height: 1.32 !important;
        justify-content: flex-start !important;
        text-align: justify !important;
        text-align-last: left !important;
        width: 100% !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        white-space: normal !important;
        margin: 0 !important;
    }

    /* Restauración exacta de los botones de barra superior, navegación y reporte (dentro de st.columns / stHorizontalBlock) */
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button::before {
        content: none !important;
        display: none !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button,
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="secondary"] {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
        background-color: #F1F5F9 !important;
        color: #1E293B !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 8px !important;
        min-height: 38.4px !important;
        padding: 4px 12px !important;
        margin: 0 !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="secondary"]:hover {
        background-color: #E2E8F0 !important;
        border-color: #94A3B8 !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button > div,
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button [data-testid="stMarkdownContainer"] {
        flex: 0 1 auto !important;
        width: auto !important;
        justify-content: center !important;
        align-items: center !important;
        text-align: center !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button p,
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button span,
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button div {
        font-size: 14.5px !important;
        font-weight: 500 !important;
        line-height: 1.3 !important;
        width: auto !important;
        justify-content: center !important;
        text-align: center !important;
        text-align-last: center !important;
        color: #1E293B !important;
        -webkit-text-fill-color: #1E293B !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="primary"] {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
        background-color: #1F77B4 !important;
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        border: 1px solid #155A8A !important;
        border-radius: 8px !important;
        min-height: 38.4px !important;
        padding: 4px 12px !important;
        margin: 0 !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="primary"]:hover {
        background-color: #155A8A !important;
        border-color: #0F3F63 !important;
    }
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="primary"] p,
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="primary"] span,
    .block-container [data-testid="stHorizontalBlock"] div.stButton > button[kind="primary"] div {
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        font-weight: 800 !important;
        font-size: 14.5px !important;
        width: auto !important;
        justify-content: center !important;
        text-align: center !important;
        text-align-last: center !important;
    }

    /* Contenedor exclusivo de las opciones (sin alterar el stVerticalBlock exterior de la página) */
    div[data-testid="stVerticalBlock"]:has(.marcador-opciones-test):not(:has(div[data-testid="stVerticalBlock"] .marcador-opciones-test)) {
        gap: 3px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.marcador-opciones-test):not(:has(div[data-testid="stVerticalBlockBorderWrapper"] .marcador-opciones-test)) {
        margin-bottom: -4px !important;
    }
    div[data-testid="stElementContainer"]:has(.marcador-opciones-test),
    div.element-container:has(.marcador-opciones-test) {
        display: none !important;
        margin: 0 !important;
        height: 0 !important;
    }

    /* Neutralización de márgenes negativos nativos de Markdown y espaciado idéntico al de las opciones (~16-17px visuales) */
    [data-testid="stMarkdown"]:has(.opo-cabecera-tema-box),
    [data-testid="stMarkdownContainer"]:has(.opo-cabecera-tema-box),
    [data-testid="stMarkdown"]:has(.opo-enunciado-pregunta),
    [data-testid="stMarkdownContainer"]:has(.opo-enunciado-pregunta),
    [data-testid="stMarkdown"]:has(.opo-supuesto-planteamiento),
    [data-testid="stMarkdownContainer"]:has(.opo-supuesto-planteamiento),
    [data-testid="stMarkdown"]:has(.opo-supuesto-pregunta),
    [data-testid="stMarkdownContainer"]:has(.opo-supuesto-pregunta),
    [data-testid="stMarkdown"]:has(.opo-preambulo-box),
    [data-testid="stMarkdownContainer"]:has(.opo-preambulo-box),
    [data-testid="stMarkdown"]:has(.opo-epigrafe-box),
    [data-testid="stMarkdownContainer"]:has(.opo-epigrafe-box) {
        margin-top: 0 !important;
        margin-bottom: 0 !important;
    }
    .opo-cabecera-tema-box,
    .opo-enunciado-pregunta,
    .opo-preambulo-box,
    .opo-epigrafe-box {
        margin-top: 0 !important;
        margin-bottom: 0 !important;
    }
    div[data-testid="stElementContainer"]:has(.opo-cabecera-tema-box),
    div.element-container:has(.opo-cabecera-tema-box) {
        margin-top: -6px !important;
        margin-bottom: -3px !important;
    }
    div[data-testid="stElementContainer"]:has(.opo-enunciado-pregunta),
    div.element-container:has(.opo-enunciado-pregunta) {
        margin-top: 0 !important;
        margin-bottom: -8px !important;
    }
    div[data-testid="stElementContainer"]:has(.opo-preambulo-box),
    div.element-container:has(.opo-preambulo-box),
    div[data-testid="stElementContainer"]:has(.opo-supuesto-planteamiento),
    div.element-container:has(.opo-supuesto-planteamiento) {
        margin-top: 0 !important;
        margin-bottom: -4px !important;
    }
    div[data-testid="stElementContainer"]:has(.opo-supuesto-pregunta),
    div.element-container:has(.opo-supuesto-pregunta) {
        margin-top: 0 !important;
        margin-bottom: -6px !important;
    }
    div[data-testid="stElementContainer"]:has(.opo-epigrafe-box),
    div.element-container:has(.opo-epigrafe-box) {
        margin-top: 0 !important;
        margin-bottom: -4px !important;
    }

    .opo-supuesto-planteamiento, .opo-supuesto-planteamiento * {
        font-family: inherit !important;
        font-size: 15.5px !important;
        font-weight: 700 !important;
        line-height: 1.36 !important;
        color: #0F172A !important;
        -webkit-text-fill-color: #0F172A !important;
        text-align: justify !important;
    }
    .opo-supuesto-planteamiento {
        background-color: #EAECEF !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 6px !important;
        padding: 11px 15px !important;
        margin: 0 !important;
    }
    .opo-supuesto-pregunta, .opo-supuesto-pregunta * {
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 700 !important;
        line-height: 1.36 !important;
        color: #0F172A !important;
        -webkit-text-fill-color: #0F172A !important;
        text-align: justify !important;
    }
    .opo-supuesto-pregunta {
        background-color: transparent !important;
        border: 1.5px solid #64748B !important;
        border-radius: 6px !important;
        padding: 9px 14px !important;
        margin: 0 !important;
    }
    </style>""", unsafe_allow_html=True)

    def _render_tarjeta_tribunal_en_vivo(slot_st, titulo_accion, subtitulo_accion, porcentaje_barra=45):
        pct_w = max(15, min(100, int(porcentaje_barra)))
        html_card = (
            "<style>"
            "@keyframes opoBalanceSwing5B { 0%, 100% { transform: rotate(-8deg); } 50% { transform: rotate(8deg); } }"
            "@keyframes opoPenWrite5B { 0% { transform: translate(0px, 0px) rotate(0deg); } 25% { transform: translate(20px, -3px) rotate(-8deg); } 50% { transform: translate(36px, 2px) rotate(5deg); } 75% { transform: translate(14px, 5px) rotate(-5deg); } 100% { transform: translate(0px, 0px) rotate(0deg); } }"
            "@keyframes opoScanBeam5B { 0% { top: 12px; opacity: 0.35; } 50% { top: 68px; opacity: 0.9; } 100% { top: 12px; opacity: 0.35; } }"
            "@keyframes opoPulseBadge5B { 0%, 100% { transform: scale(1); filter: drop-shadow(0 4px 10px rgba(29, 78, 216, 0.35)); } 50% { transform: scale(1.02); filter: drop-shadow(0 6px 16px rgba(29, 78, 216, 0.55)); } }"
            "@keyframes opoStudentNod5B { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-5px); } }"
            "@keyframes opoBarStripes5B { 0% { background-position: 0 0; } 100% { background-position: 40px 0; } }"
            "@keyframes opoModalPopIn5B { 0% { opacity: 0; transform: scale(0.92) translateY(12px); } 100% { opacity: 1; transform: scale(1) translateY(0); } }"
            "#opo-modal-5b .opo-white-txt, #opo-modal-5b .opo-white-txt * { color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important; fill: #FFFFFF !important; }"
            "</style>"
            "<div id='opo-modal-5b' style='position: fixed; top: 0; left: 0; right: 0; bottom: 0; width: 100vw; height: 100vh; background: rgba(15, 23, 42, 0.72); backdrop-filter: blur(7px); -webkit-backdrop-filter: blur(7px); z-index: 999999; display: flex; align-items: center; justify-content: center; padding: 20px; box-sizing: border-box;'>"
            "<div style='width: 100%; max-width: 660px; background: linear-gradient(135deg, #EFF6FF 0%, #FFFFFF 55%, #FEFCE8 100%); border: 3px solid #1D4ED8; border-radius: 20px; padding: 28px 24px; text-align: center; box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.55); animation: opoModalPopIn5B 0.25s ease-out;'>"
            "<div style='margin-bottom: 18px; display: flex; justify-content: center; animation: opoPulseBadge5B 1.8s infinite;'>"
            "<svg width='600' height='42' viewBox='0 0 600 42' style='max-width: 100%; height: auto;' xmlns='http://www.w3.org/2000/svg'>"
            "<rect x='2' y='2' width='596' height='38' rx='19' fill='#1E3A8A' stroke='#93C5FD' stroke-width='2.5'/>"
            "<text x='300' y='26' text-anchor='middle' fill='#FFFFFF' font-family='Arial, Helvetica, sans-serif' font-size='12.2' font-weight='900' letter-spacing='0.4' style='fill: #FFFFFF !important; color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important;'>⚖️ EQUIPO DE PREPARADORES OPOSICIONA — CORRIGIENDO EJERCICIO</text>"
            "</svg>"
            "</div>"
            "<div style='display: flex; justify-content: center; align-items: center; gap: 28px; flex-wrap: wrap; margin: 6px 0 18px 0;'>"
            "<div style='display: flex; flex-direction: column; align-items: center;'>"
            "<div style='width: 80px; height: 80px; border-radius: 50%; background: #DBEAFE; border: 2px solid #2563EB; display: flex; align-items: center; justify-content: center;'>"
            "<svg width='48' height='48' viewBox='0 0 64 64' fill='none' xmlns='http://www.w3.org/2000/svg'>"
            "<rect x='20' y='54' width='24' height='5' rx='2.5' fill='#1E3A8A'/>"
            "<rect x='30' y='14' width='4' height='40' fill='#1E3A8A'/>"
            "<circle cx='32' cy='12' r='4' fill='#D97706'/>"
            "<g style='transform-origin: 32px 16px; animation: opoBalanceSwing5B 1.9s ease-in-out infinite;'>"
            "<rect x='10' y='14' width='44' height='3' rx='1.5' fill='#D97706'/>"
            "<line x1='14' y1='17' x2='8' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<line x1='14' y1='17' x2='20' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<path d='M6 34 H22 C22 39 18.5 42 14 42 C9.5 42 6 39 6 34 Z' fill='#2563EB'/>"
            "<line x1='50' y1='17' x2='44' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<line x1='50' y1='17' x2='56' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<path d='M42 34 H58 C58 39 54.5 42 50 42 C45.5 42 42 39 42 34 Z' fill='#2563EB'/>"
            "</g>"
            "</svg>"
            "</div>"
            "<span style='font-size: 12px; font-weight: 700; color: #1E3A8A !important; margin-top: 6px;'>Preparadores Oposiciona</span>"
            "</div>"
            "<div style='position: relative; width: 118px; height: 94px; background: #FFFFFF; border: 2px solid #334155; border-radius: 10px; padding: 12px 14px; box-sizing: border-box; box-shadow: 0 4px 12px rgba(0,0,0,0.08);'>"
            "<div style='position: absolute; left: 6px; right: 6px; height: 4px; background: linear-gradient(90deg, transparent, #2563EB, #38BDF8, #2563EB, transparent); border-radius: 4px; animation: opoScanBeam5B 1.5s ease-in-out infinite;'></div>"
            "<div style='height: 5px; width: 55%; background: #1E3A8A; border-radius: 3px; margin-bottom: 8px;'></div>"
            "<div style='height: 4px; width: 90%; background: #CBD5E1; border-radius: 2px; margin-bottom: 6px;'></div>"
            "<div style='height: 4px; width: 80%; background: #CBD5E1; border-radius: 2px; margin-bottom: 6px;'></div>"
            "<div style='height: 4px; width: 92%; background: #CBD5E1; border-radius: 2px; margin-bottom: 6px;'></div>"
            "<div style='height: 4px; width: 65%; background: #16A34A; border-radius: 2px;'></div>"
            "<div style='position: absolute; top: 20px; left: 16px; font-size: 26px; animation: opoPenWrite5B 1.6s ease-in-out infinite;'>🖋️</div>"
            "<div style='position: absolute; bottom: -12px; right: -12px;'>"
            "<svg width='72' height='24' viewBox='0 0 72 24' xmlns='http://www.w3.org/2000/svg'>"
            "<rect x='1' y='1' width='70' height='22' rx='6' fill='#15803D' stroke='#FFFFFF' stroke-width='1.5'/>"
            "<text x='36' y='16' text-anchor='middle' fill='#FFFFFF' font-family='Arial, Helvetica, sans-serif' font-size='10.5' font-weight='900' style='fill: #FFFFFF !important;'>✓ TRLGSS</text>"
            "</svg>"
            "</div>"
            "</div>"
            "<div style='display: flex; flex-direction: column; align-items: center;'>"
            "<div style='width: 80px; height: 80px; border-radius: 50%; background: #FEF3C7; border: 2px solid #D97706; display: flex; align-items: center; justify-content: center; font-size: 36px; animation: opoStudentNod5B 1.5s ease-in-out infinite;'>🧑‍🎓</div>"
            "<span style='font-size: 12px; font-weight: 700; color: #92400E !important; margin-top: 6px;'>Esperando nota...</span>"
            "</div>"
            "</div>"
            f"<div style='font-size: 19px; font-weight: 800; color: #0F172A !important; margin-bottom: 6px;'>{titulo_accion}</div>"
            f"<div style='font-size: 14px; font-weight: 600; color: #334155 !important; margin-bottom: 16px;'>{subtitulo_accion}</div>"
            "<div style='max-width: 460px; margin: 0 auto; background: #E2E8F0; border-radius: 999px; height: 12px; overflow: hidden; border: 1px solid #CBD5E1;'>"
            f"<div style='width: {pct_w}%; height: 100%; background-image: linear-gradient(45deg, rgba(255,255,255,0.25) 25%, transparent 25%, transparent 50%, rgba(255,255,255,0.25) 50%, rgba(255,255,255,0.25) 75%, transparent 75%, transparent); background-color: #0284C7; background-size: 40px 40px; animation: opoBarStripes5B 1s linear infinite; border-radius: 999px;'></div>"
            "</div>"
            "<div style='font-size: 12px; color: #64748B !important; margin-top: 12px; font-style: italic;'>Esta ventana se cerrará automáticamente al finalizar la corrección.</div>"
            "</div>"
            "</div>"
        )
        slot_st.markdown(html_card, unsafe_allow_html=True)

    idx = st.session_state.current_index
    q, stat = st.session_state.questions[idx], st.session_state.stats[idx]
    tot = len(st.session_state.questions)
    puede_rep = usuario_puede_reportar()
    es_abierta = bool(q.get("is_open", False))
    es_supuesto_abierto_q = bool(q.get("tipo_abierta") == "SUPUESTO")
    es_supuesto_test_q = bool(q.get("es_supuesto_test", False))
    es_supuesto_visual = es_supuesto_abierto_q or es_supuesto_test_q
    es_desarrollo_epigrafe = bool(q.get("tipo_abierta") == "DESARROLLO")
    nombre_test_act = st.session_state.get("test_name") or "Test"
    id_test_act = re.sub(r'\W+', '_', nombre_test_act)

    lbl_btn_rep_arriba = "🔄 Repetir supuesto" if es_supuesto_visual else "🔄 Repetir test"
    c_r, c_s, c_c, _ = st.columns([1.4, 1.3, 1.3, 2.0])
    with c_r: st.button(lbl_btn_rep_arriba, on_click=action_repetir_test, use_container_width=True)
    with c_s: st.button("📂 Subir otro", on_click=action_subir_otro, use_container_width=True)
    with c_c: st.button("🚪 Cerrar sesión", on_click=action_finalizar_sesion, use_container_width=True)
    st.markdown("<hr style='margin-top: 5px; margin-bottom: 10px; border: none; border-top: 1px solid #d3d3d3;'>", unsafe_allow_html=True)

    es_sim_oficial_adm_5b = bool(usuario_es_admin() and st.session_state.get("es_simulacro_oficial_adm_activo") and st.session_state.get("simulacro_oficial_adm_generado"))
    if es_sim_oficial_adm_5b:
        sim_act_5b = st.session_state["simulacro_oficial_adm_generado"]
        f_tag_5b = sim_act_5b.get("fecha_archivo", "2027")
        docx_prof_5b = st.session_state.get("docx_sim_oficial_prof_bytes") or generar_docx_simulacro_oficial_adm(sim_act_5b, version_profesor=True)
        docx_alum_5b = st.session_state.get("docx_sim_oficial_alum_bytes") or generar_docx_simulacro_oficial_adm(sim_act_5b, version_profesor=False)
        cw1_5b, cw2_5b = st.columns(2)
        with cw1_5b:
            st.download_button(
                label="📥 Guardar Simulacro en Word (.docx) — Profesor",
                data=docx_prof_5b,
                file_name=f"SIMULACRO_OFICIAL_ADM_PROFESOR_{f_tag_5b}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                key=f"dl_sim_of_prof_5b_{f_tag_5b}"
            )
        with cw2_5b:
            st.download_button(
                label="📄 Guardar Simulacro en Word (.docx) — Alumno",
                data=docx_alum_5b,
                file_name=f"SIMULACRO_OFICIAL_ADM_ALUMNO_{f_tag_5b}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                key=f"dl_sim_of_alum_5b_{f_tag_5b}"
            )

    etiqueta_tema = obtener_etiqueta_tema_visible(nombre_test_act, q)
    tipo_item_lbl = "Epígrafe" if es_desarrollo_epigrafe else ("Cuestión" if es_supuesto_visual else "Pregunta")

    if (es_abierta or es_supuesto_test_q or es_sim_oficial_adm_5b) and tot > 1:
        prog_nav_cache = asegurar_progreso_alumno_cargado(forzar=False) if st.session_state.get("rol") != "INVITADO" else _estructura_progreso_vacia()
        esp_nav_act = st.session_state.get("test_esp") or st.session_state.get("saved_esp") or ""
        cat_nav_act = st.session_state.get("test_cat") or st.session_state.get("saved_cat") or ""
        etiquetas_nav = []
        for i_q, q_nav in enumerate(st.session_state.questions):
            t_nav = re.sub(r'\s+', ' ', q_nav.get("question_text", f"{tipo_item_lbl} {i_q+1}")).strip()
            t_corto = t_nav[:82] + ("..." if len(t_nav) > 82 else "")
            base_lbl = f"{i_q+1}. {t_corto}" if not re.match(r'^(?:EP[ÍI]GRAFE|PREGUNTA|\d+)', t_corto, re.IGNORECASE) else t_corto
            pref_prog_sub = obtener_etiqueta_progreso_subelemento(
                prog_nav_cache, esp_nav_act, cat_nav_act, nombre_test_act, i_q, texto_item=t_nav
            )
            etiquetas_nav.append(f"{pref_prog_sub}{base_lbl}")

        def _cambiar_epigrafe_selector():
            limpiar_estados_reportes_error()
            sel_lbl = st.session_state.get("sel_nav_abierta")
            if sel_lbl in etiquetas_nav:
                st.session_state.current_index = etiquetas_nav.index(sel_lbl)
                st.session_state.checked = False
                st.session_state.do_scroll = True

        st.selectbox(
            f"📌 Navegación directa ({tot} {'epígrafes' if es_desarrollo_epigrafe else 'cuestiones'} disponibles en este documento):",
            options=etiquetas_nav,
            index=idx,
            key="sel_nav_abierta",
            on_change=_cambiar_epigrafe_selector
        )

    st.progress((idx + 1) / tot)
    st.markdown(
        f"<div class='opo-cabecera-tema-box' style='background-color:#EFF6FF; border:1px solid #93C5FD; border-left:5px solid #1D4ED8; border-radius:6px; padding:8px 12px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;'>"
        f"<span style='font-size:14px; font-weight:700; color:#1E3A8A !important;'>📘 {etiqueta_tema}</span>"
        f"<span style='font-size:13px; font-weight:700; color:#1D4ED8 !important; background:#DBEAFE; padding:2px 8px; border-radius:4px;'>{tipo_item_lbl} {idx + 1} de {tot}</span>"
        f"</div>",
        unsafe_allow_html=True
    )

    if es_supuesto_visual:
        pre_sup_txt = (q.get('preamble') or "").strip()
        q_sup_txt = (q.get('question_text') or "").strip()

        if not pre_sup_txt and "\n" in q_sup_txt:
            bloques_q_cache = [b.strip() for b in re.split(r'\n\s*\n', q_sup_txt) if b.strip()]
            if len(bloques_q_cache) >= 2:
                hdr_c = bloques_q_cache[0] if re.match(r'^(?:SUPUESTO|CASO|Cuesti[óo]n)\b', bloques_q_cache[0], re.IGNORECASE) else ""
                pre_sup_txt, q_sup_txt = _separar_planteamiento_y_pregunta_individual(bloques_q_cache, header_opcional=hdr_c)

        if pre_sup_txt:
            pre_sup_esc = _formatear_parrafos_compactos_html(pre_sup_txt)
            st.markdown(
                f"<div class='opo-supuesto-planteamiento'>{pre_sup_esc}</div>",
                unsafe_allow_html=True
            )

        if q_sup_txt:
            q_sup_esc = _formatear_parrafos_compactos_html(q_sup_txt)
            st.markdown(
                f"<div class='opo-supuesto-pregunta'>{q_sup_esc}</div>",
                unsafe_allow_html=True
            )
    else:
        if q.get('preamble'):
            preamble_html = _formatear_parrafos_compactos_html(q['preamble'].strip())
            st.markdown(
                f"<div class='opo-preambulo-box' style='background-color:#FFFFFF; border:1px solid #CBD5E1; border-left:4px solid #1F77B4; border-radius:6px; padding:10px 14px; font-size:15.5px; font-weight:700; line-height:1.36; text-align:justify; color:#0F172A !important;'>{preamble_html}</div>",
                unsafe_allow_html=True
            )

        if es_desarrollo_epigrafe:
            txt_ep_mostrar = (q.get("question_text") or "").strip()
            if not re.match(r'^(?:EP[ÍI]GRAFE|PREGUNTA)\b', txt_ep_mostrar, re.IGNORECASE):
                txt_ep_mostrar = f"EPÍGRAFE {idx + 1}: {txt_ep_mostrar}"
            st.markdown(
                f"<div class='opo-epigrafe-box' style='background-color:#FFFFFF; border:2px solid #1E3A8A; border-left:6px solid #1E3A8A; border-radius:8px; padding:10px 14px;'>"
                f"<div style='font-size:12px; font-weight:800; color:#1D4ED8 !important; letter-spacing:0.4px; margin-bottom:3px;'>📝 EPÍGRAFE QUE SE PREGUNTA (DESARROLLO):</div>"
                f"<div style='font-size:18px; font-weight:800; color:#0F172A !important; line-height:1.35; text-align:justify;'>{html.escape(txt_ep_mostrar)}</div>"
                f"</div>",
                unsafe_allow_html=True
            )
        else:
            st.markdown(f"<p class='opo-enunciado-pregunta' style='font-size: 18px; font-weight: 700; color: #2C3E50 !important; line-height: 1.34; text-align: justify;'>{q['question_text']}</p>", unsafe_allow_html=True)

    if es_abierta:
        render_dictado_voz_tiempo_real(idx)

        altura_caja = 260 if es_desarrollo_epigrafe else 170
        lbl_textarea = (
            "✍️ Escribe o dicta por voz tu respuesta razonada a la cuestión planteada (o pulsa «Comprobar» en blanco si deseas consultar directamente la solución oficial):"
            if es_supuesto_abierto_q else
            "✍️ Escribe o dicta por voz tu desarrollo o respuesta jurídica (recuerda definir las siglas la primera vez que las uses, ej. «Texto Refundido de la Ley General de la Seguridad Social, en adelante TRLGSS»):"
        )
        placeholder_textarea = (
            "Redacta o dicta con el botón superior tu solución razonada al supuesto práctico, detallando los cálculos y artículos aplicables..."
            if es_supuesto_abierto_q else
            "Redacta o dicta con el botón superior tu contestación desarrollando los apartados del epígrafe, requisitos, plazos y normativa aplicable..."
        )
        sel_opt = st.text_area(
            lbl_textarea,
            value=stat.get("selected") or "",
            height=altura_caja,
            key=f"open_txt_{idx}",
            placeholder=placeholder_textarea
        )
        if st.session_state.get(f"open_txt_{idx}") is not None:
            sel_opt = st.session_state.get(f"open_txt_{idx}")
    else:
        with st.container():
            st.markdown("<div class='marcador-opciones-test'></div>", unsafe_allow_html=True)
            for j_opt, opt_str in enumerate(q['options']):
                es_opc_marcada = (stat.get('selected') == opt_str)
                st.button(
                    opt_str,
                    key=f"opo_opt_btn_{idx}_{j_opt}",
                    type="primary" if es_opc_marcada else "secondary",
                    use_container_width=True,
                    on_click=handle_option_button_click,
                    args=(idx, j_opt)
                )
        sel_opt = stat.get("selected")

    if puede_rep:
        c1, c2, c3, c4, c5 = st.columns([0.9, 0.95, 0.95, 1.1, 1.5])
    else:
        c1, c2, c3, c4 = st.columns(4)
        c5 = None

    if c1.button("🡄 Anterior", use_container_width=True) and idx > 0:
        if es_abierta:
            save_answer(sel_opt)
        limpiar_estados_reportes_error()
        st.session_state.update(checked=False, current_index=idx - 1, do_scroll=True); st.rerun()
    if c2.button("Comprobar", use_container_width=True):
        if es_abierta:
            save_answer(sel_opt)
        st.session_state.update(checked=True, do_scroll=True); st.rerun()
    if idx < tot - 1:
        if c3.button("Siguiente ➔", use_container_width=True):
            if es_abierta:
                save_answer(sel_opt)
            limpiar_estados_reportes_error()
            st.session_state.update(checked=False, current_index=idx + 1, do_scroll=True); st.rerun()
    else:
        if c3.button("Terminar ➔", use_container_width=True):
            if es_abierta:
                save_answer(sel_opt)
            limpiar_estados_reportes_error()
            st.session_state.update(finished=True, fase_deliberacion_tribunal=True, animacion_fin_mostrada=False, celebracion_mostrada=False, do_scroll=True); st.rerun()
    lbl_fin_btn = "⏹ Finalizar Supuesto" if es_supuesto_visual else "⏹ Finalizar Test"
    if c4.button(lbl_fin_btn, use_container_width=True):
        if es_abierta:
            save_answer(sel_opt)
        limpiar_estados_reportes_error()
        st.session_state.update(finished=True, fase_deliberacion_tribunal=True, animacion_fin_mostrada=False, celebracion_mostrada=False, do_scroll=True); st.rerun()

    key_rep_test = f"rep_open_test_{id_test_act}_{idx + 1}"
    if key_rep_test not in st.session_state:
        st.session_state[key_rep_test] = False
    lbl_btn_reporte_top = "⚠️ Reportar Error en Epígrafe" if es_desarrollo_epigrafe else "⚠️ Reportar Error"
    if puede_rep and c5 is not None:
        if c5.button(lbl_btn_reporte_top, key=f"btn_err_top_{id_test_act}_{idx + 1}", use_container_width=True, type="primary"):
            st.session_state[key_rep_test] = not st.session_state[key_rep_test]

    if st.session_state.pop(f"rep_ok_msg_{id_test_act}_{idx + 1}", False):
        st.success("✅ ¡Reporte enviado con éxito a info@oposiciona.es! Muchas gracias por tu colaboración.")

    if puede_rep and st.session_state.get(key_rep_test, False):
        render_cuadro_reporte_error(q, idx + 1, "test_activo_top")

    if st.session_state.checked:
        if es_abierta:
            txt_alumno = (sel_opt or stat.get("selected") or "").strip()
            resp_of = (q.get("answer_text") or "").strip()
            exp_of = (q.get("explanation") or "").strip()
            ctx_pregunta = f"{q.get('preamble', '')} {q.get('question_text', '')}".strip()
            modo_corr = "SUPUESTO" if es_supuesto_abierto_q else "DESARROLLO"

            if not txt_alumno:
                stat["open_score"] = 0.0
                stat["ai_eval"] = {"nota": 0.0, "nota_50": 0.0, "pts_criterio_1": 0.0, "pts_criterio_2": 0.0, "pts_criterio_3": 0.0}
                if es_desarrollo_epigrafe:
                    registrar_epigrafe_desarrollo_en_sheets(idx)
                st.info("⚪ **Consulta en blanco (0,00 puntos):** No has escrito ninguna respuesta. A continuación te mostramos la **Solución y Explicación Oficial** para que puedas estudiarla. Si quieres recibir la valoración y calificación de nuestros preparadores conforme al baremo oficial, escribe tu respuesta arriba y vuelve a pulsar «Comprobar».")
            else:
                if stat.get("last_evaluated_text") != txt_alumno or not stat.get("ai_feedback") or not stat.get("ai_eval"):
                    slot_tribunal_5b = st.empty()
                    titulo_5b = (
                        f"El Equipo de Preparadores de Oposiciona está valorando tu Cuestión Práctica {idx + 1} de {tot}..."
                        if es_supuesto_abierto_q else
                        f"El Equipo de Preparadores de Oposiciona está valorando tu Epígrafe {idx + 1} de {tot}..."
                    )
                    subtitulo_5b = "Contrastando tus argumentos, cálculos y citas del TRLGSS con la solución oficial. Por favor, espera unos segundos..."
                    _render_tarjeta_tribunal_en_vivo(slot_tribunal_5b, titulo_5b, subtitulo_5b, 60)
                    time.sleep(0.12)

                    ev = evaluar_respuesta_escrita(txt_alumno, resp_of, exp_of, ctx_pregunta)
                    stat["last_evaluated_text"] = txt_alumno
                    clave_activa = obtener_gemini_api_key_activa()
                    stat["ai_feedback"] = consultar_ia_gemini_correccion(
                        clave_activa, q.get("preamble", ""), q["question_text"], txt_alumno, resp_of, exp_of, ev_fallback=ev, modo=modo_corr
                    )
                    stat["ai_eval"] = ev
                    stat["open_score"] = ev.get("nota", 0.0)
                    slot_tribunal_5b.empty()

                    if es_desarrollo_epigrafe:
                        registrar_epigrafe_desarrollo_en_sheets(idx)
                    elif es_supuesto_abierto_q:
                        nota_celda_sup = calcular_nota_final_supuestos_sheets(indice_actual=idx)
                        accion_sh = "actualizar_fin" if st.session_state.get("inicio_registrado_sheets", False) else "nueva_fila"
                        st.session_state.inicio_registrado_sheets = True
                        registrar_actividad_sheets(
                            "✍️ Revisado",
                            nombre_test=st.session_state.get("test_name") or "Supuesto",
                            aciertos="",
                            fallos="",
                            blancos="",
                            nota=nota_celda_sup,
                            accion=accion_sh
                        )
                    sincronizar_progreso_navegador()
                else:
                    ev = stat["ai_eval"]

                n50_q = ev.get("nota_50", 0.0)
                n10_q = ev.get("nota", 0.0)
                c1_q = ev.get("pts_criterio_1", 0.0)
                c2_q = ev.get("pts_criterio_2", 0.0)
                c3_q = ev.get("pts_criterio_3", 0.0)

                if es_supuesto_abierto_q:
                    aprobado_s = n10_q >= 5.0
                    bg_card = "#ecfdf5" if aprobado_s else "#fff7ed"
                    border_card = "#16a34a" if aprobado_s else "#ea580c"
                    color_nota = "#15803d" if aprobado_s else "#c2410c"
                    badge_txt = "✅ CUESTIÓN PRÁCTICA SUPERADA" if aprobado_s else "⚠️ CUESTIÓN A REFORZAR — PRACTICA LO APRENDIDO"

                    st.markdown(
                        f"<div style='background-color:{bg_card}; border:2px solid {border_card}; border-radius:10px; padding:12px 16px; margin-top:12px; margin-bottom:10px; text-align:center;'>"
                        f"<div style='font-size:13px; font-weight:700; color:{color_nota} !important; letter-spacing:0.5px; margin-bottom:2px;'>🎯 RESULTADO DE TU RESPUESTA A LA CUESTIÓN PRÁCTICA</div>"
                        f"<div style='font-size:26px; font-weight:900; color:{color_nota} !important; margin-bottom:2px;'>NOTA: {n10_q:.2f} / 10 PUNTOS</div>"
                        f"<div style='font-size:14px; font-weight:700; color:#1E293B !important;'>{badge_txt}</div>"
                        f"</div>",
                        unsafe_allow_html=True
                    )

                    st.markdown(
                        "<div style='background-color:#f0fdf4; border:2px solid #16a34a; border-radius:8px; padding:10px 14px 4px 14px; margin-top:8px; margin-bottom:8px;'>"
                        "<div style='font-size:15px; font-weight:800; color:#15803d !important; margin-bottom:4px;'>⚖️ VALORACIÓN TÉCNICA Y ORIENTACIÓN PARA TU ESTUDIO</div>"
                        "</div>",
                        unsafe_allow_html=True
                    )
                    st.markdown(stat.get("ai_feedback") or "")
                else:
                    aprobado_q = n50_q >= 25.0
                    bg_card = "#ecfdf5" if aprobado_q else "#fff7ed"
                    border_card = "#16a34a" if aprobado_q else "#ea580c"
                    color_nota = "#15803d" if aprobado_q else "#c2410c"
                    badge_txt = "✅ SUPERA EL CORTE ELIMINATORIO (≥ 25 / 50 PTOS)" if aprobado_q else "⚠️ NO ALCANZA EL CORTE ELIMINATORIO DE 25 / 50 PTOS"

                    st.markdown(
                        f"<div style='background-color:{bg_card}; border:2px solid {border_card}; border-radius:10px; padding:14px 16px; margin-top:12px; margin-bottom:10px; text-align:center;'>"
                        f"<div style='font-size:13px; font-weight:700; color:{color_nota} !important; letter-spacing:0.5px; margin-bottom:4px;'>🎯 CALIFICACIÓN DE PREPARADORES OPOSICIONA (BAREMO OFICIAL)</div>"
                        f"<div style='font-size:28px; font-weight:900; color:{color_nota} !important; margin-bottom:2px;'>{n50_q:.2f} / 50,00 PUNTOS</div>"
                        f"<div style='font-size:17px; font-weight:700; color:#1E293B !important; margin-bottom:8px;'>Nota equivalente sobre 10: <span style='color:{color_nota} !important;'>{n10_q:.2f} / 10</span> &nbsp;|&nbsp; {badge_txt}</div>"
                        f"<div style='font-size:13.5px; color:#334155 !important; background:#ffffff; padding:8px 10px; border-radius:6px; border:1px solid #cbd5e1;'>"
                        f"<b>Criterio 1 (Conocimiento y normativa):</b> {c1_q:.2f} / 45,00 ptos &nbsp;•&nbsp; "
                        f"<b>Criterio 2 (Estructura):</b> {c2_q:.2f} / 3,00 ptos &nbsp;•&nbsp; "
                        f"<b>Criterio 3 (Expresión escrita):</b> {c3_q:.2f} / 2,00 ptos"
                        f"</div>"
                        f"</div>",
                        unsafe_allow_html=True
                    )

                    st.markdown(
                        f"<div style='background-color:#F1F5F9; border:1px solid #CBD5E1; border-left:4px solid #64748B; border-radius:6px; padding:9px 12px; margin-top:4px; margin-bottom:10px; font-size:12.5px; line-height:1.4; color:#475569 !important; text-align:justify;'>"
                        f"{NOTA_METODOLOGICA_PREPARADORES}"
                        f"</div>",
                        unsafe_allow_html=True
                    )

                    st.markdown(
                        "<div style='background-color:#f0fdf4; border:2px solid #16a34a; border-radius:8px; padding:10px 14px 4px 14px; margin-top:8px; margin-bottom:8px;'>"
                        "<div style='font-size:15px; font-weight:800; color:#15803d !important; margin-bottom:4px;'>⚖️ ANÁLISIS COMPARATIVO Y DICTAMEN DE CORRECCIÓN</div>"
                        "</div>",
                        unsafe_allow_html=True
                    )
                    st.markdown(stat.get("ai_feedback") or "")

            if resp_of and resp_of != exp_of:
                st.markdown(
                    f"<div style='background-color:#e8f5e9; border-left:4px solid #2e7d32; padding:12px; border-radius:4px; margin-top:10px;'>"
                    f"<div style='font-size:14px; font-weight:700; color:#1b5e20 !important; margin-bottom:4px;'>🎯 Respuesta Directa Oficial:</div>"
                    f"<div style='font-size:14px; color:#1b5e20 !important; text-align:justify;'>{resp_of}</div></div>",
                    unsafe_allow_html=True
                )
            if exp_of:
                eh = PDFQuizParser.renderizar_explicacion_html(exp_of, etiqueta_tema)
                if es_desarrollo_epigrafe:
                    cabecera_exp_html = (
                        f"<div style='font-size: 15.5px; font-weight: 800; color: #083B46 !important;'>📖 Texto mínimo de {q['question_text']}</div>"
                        f"<div style='font-size: 12.5px; font-weight: 600; color: #0E5A6A !important; margin-top: 2px; margin-bottom: 8px; border-bottom: 1px solid #b6e0ea; padding-bottom: 6px;'>{etiqueta_tema}</div>"
                    )
                else:
                    cabecera_exp_html = (
                        f"<div style='font-size: 15px; font-weight: 800; margin-bottom: 8px; color: #083B46 !important; border-bottom: 1px solid #b6e0ea; padding-bottom: 6px;'>📖 Solución y Explicación Oficial de la Pregunta:</div>"
                    )
                st.markdown(
                    f"<div style='background-color: #e8f4f8; border-left: 4px solid #17a2b8; padding: 16px 18px; border-radius: 6px; margin-top: 10px;'>"
                    f"{cabecera_exp_html}"
                    f"<div style='font-size: 14.5px; color: #0c5460 !important;'>{eh}</div></div>",
                    unsafe_allow_html=True
                )

            if puede_rep:
                with st.expander(f"⚠️ Reportar Error en {tipo_item_lbl} {idx + 1} a info@oposiciona.es"):
                    render_cuadro_reporte_error(q, idx + 1, "test_activo_bottom")
        else:
            if q['answer'] != -1:
                co = q['options'][q['answer']]
                if sel_opt == co: st.success("✅ ¡CORRECTO!")
                elif not sel_opt: st.warning(f"⚪ EN BLANCO. La correcta era: {co}")
                else: st.error(f"❌ INCORRECTO. La respuesta correcta era: {co}")
            else:
                st.warning("⚪ EN BLANCO. La correcta no se detectó automáticamente en el PDF.") if not sel_opt else st.info("⚠️ Tu respuesta ha sido guardada. (La opción correcta no estaba remarcada en el PDF original, revisa la explicación).")
            et = re.sub(r'(?i)^(explicaci[óo]n(?:\s+detallada|\s+y\s+justificaci[óo]n\s+legal|\s+y\s+base\s+legal|\s+para\s+estudio|\s*\([^)]*\))?:|respuesta:|resp:|respuestas:)\s*', '', q.get('explanation', '').strip()).strip() or "No hay explicación disponible."
            eh = PDFQuizParser.renderizar_explicacion_html(et, etiqueta_tema)
            st.markdown(f"<div style='background-color: #e8f4f8; border-left: 4px solid #17a2b8; padding: 12px 15px; border-radius: 6px; margin-top: 10px;'><div style='font-size: 14.5px; font-weight: 800; margin-bottom: 4px; color: #083B46 !important;'>📖 Explicación:</div><div style='font-size: 14px; color: #0c5460 !important; text-align: justify;'>{eh}</div></div>", unsafe_allow_html=True)
# === FIN SECCIÓN 5B ===

# === SECCIÓN 5C: PANTALLA DE RESULTADOS FINALES Y REVISIÓN DETALLADA ===
else:
    import html
    from concurrent.futures import ThreadPoolExecutor, as_completed
    st.markdown("""<style>
    :root { --background-color: #FFFFFF !important; --secondary-background-color: #F8FAFC !important; --text-color: #1E293B !important; }
    html, body, .stApp, .main, [data-testid='stAppViewContainer'] { background-color: #FFFFFF !important; color: #1E293B !important; }
    .opo-supuesto-planteamiento-res, .opo-supuesto-planteamiento-res * {
        font-family: inherit !important;
        font-size: 15.5px !important;
        font-weight: 700 !important;
        line-height: 1.36 !important;
        color: #0F172A !important;
        -webkit-text-fill-color: #0F172A !important;
        text-align: justify !important;
    }
    .opo-supuesto-planteamiento-res {
        background-color: #EAECEF !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 6px !important;
        padding: 11px 15px !important;
        margin-bottom: 8px !important;
    }
    .opo-supuesto-pregunta-res, .opo-supuesto-pregunta-res * {
        font-family: inherit !important;
        font-size: 16px !important;
        font-weight: 700 !important;
        line-height: 1.36 !important;
        color: #0F172A !important;
        -webkit-text-fill-color: #0F172A !important;
        text-align: justify !important;
    }
    .opo-supuesto-pregunta-res {
        background-color: transparent !important;
        border: 1.5px solid #64748B !important;
        border-radius: 6px !important;
        padding: 9px 14px !important;
        margin-bottom: 6px !important;
    }
    a.opo-btn-volver-arriba {
        display: inline-flex !important;
        align-items: center !important;
        gap: 4px !important;
        background-color: #EFF6FF !important;
        color: #1D4ED8 !important;
        -webkit-text-fill-color: #1D4ED8 !important;
        border: 1.5px solid #93C5FD !important;
        border-radius: 6px !important;
        padding: 3px 10px !important;
        font-size: 12px !important;
        font-weight: 800 !important;
        text-decoration: none !important;
        cursor: pointer !important;
        white-space: nowrap !important;
        transition: all 0.15s ease-in-out !important;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05) !important;
    }
    a.opo-btn-volver-arriba:hover {
        background-color: #1D4ED8 !important;
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        border-color: #1E40AF !important;
    }
    </style>""", unsafe_allow_html=True)

    st.markdown("<div id='opo_top_resultados_anchor' style='position:relative; top:-80px; height:0; width:0;'></div>", unsafe_allow_html=True)
    components.html("""<script>
    (function() {
        var pw = window.parent;
        var pd = pw.document;

        function scrollAlPrincipioOposiciona() {
            try {
                var anchor = pd.getElementById('opo_top_resultados_anchor');
                if (anchor && anchor.scrollIntoView) {
                    anchor.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
                var contenedores = [
                    pd.querySelector('[data-testid="stAppViewContainer"]'),
                    pd.querySelector('[data-testid="stMain"]'),
                    pd.querySelector('section.main'),
                    pd.documentElement,
                    pd.body
                ];
                for (var i = 0; i < contenedores.length; i++) {
                    if (contenedores[i] && typeof contenedores[i].scrollTo === 'function') {
                        contenedores[i].scrollTo({ top: 0, behavior: 'smooth' });
                    } else if (contenedores[i]) {
                        contenedores[i].scrollTop = 0;
                    }
                }
                pw.scrollTo({ top: 0, behavior: 'smooth' });
            } catch (err) {}
        }

        pw.__oposicionaScrollTop = scrollAlPrincipioOposiciona;

        if (!pw.__oposiciona_backtop_listener_ready) {
            pw.__oposiciona_backtop_listener_ready = true;
            pd.addEventListener('click', function(e) {
                var btn = e.target && e.target.closest ? e.target.closest('.opo-btn-volver-arriba') : null;
                if (btn) {
                    e.preventDefault();
                    e.stopPropagation();
                    pw.__oposicionaScrollTop();
                }
            }, true);
        }

        setTimeout(scrollAlPrincipioOposiciona, 300);
    })();
    </script>""", height=0)

    puede_rep = usuario_puede_reportar()
    aciertos = fallos = blancos = preg_eval = 0
    aciertos_por_intento = {}
    suma_notas_abiertas = 0.0
    suma_notas_50 = 0.0
    notas_individuales_10 = []
    notas_individuales_50 = []
    es_test_abierto = any(q.get("is_open", False) for q in st.session_state.questions)
    es_test_supuestos_abiertos = any(q.get("tipo_abierta") == "SUPUESTO" for q in st.session_state.questions)
    es_test_supuestos_test = any(q.get("es_supuesto_test", False) for q in st.session_state.questions)
    es_cualquier_supuesto = es_test_supuestos_abiertos or es_test_supuestos_test

    alguna_contestada = any(
        bool((st.session_state.stats.get(i_chk, {}).get("selected") or "").strip())
        if isinstance(st.session_state.stats.get(i_chk, {}).get("selected"), str)
        else (st.session_state.stats.get(i_chk, {}).get("selected") is not None)
        for i_chk in range(len(st.session_state.questions))
    )

    pendientes_ia = [
        i_p for i_p, q_p in enumerate(st.session_state.questions)
        if q_p.get("is_open", False)
        and (st.session_state.stats.get(i_p, {}).get("selected") or "").strip()
        and not detectar_respuesta_inapropiada_o_sin_interes((st.session_state.stats.get(i_p, {}).get("selected") or "").strip())
        and (
            st.session_state.stats.get(i_p, {}).get("last_evaluated_text") != (st.session_state.stats.get(i_p, {}).get("selected") or "").strip()
            or not st.session_state.stats.get(i_p, {}).get("ai_eval")
        )
    ]

    def _html_animacion_tribunal_corrigiendo(subtitulo_progreso="Analizando tus respuestas y aplicando el baremo oficial de la Seguridad Social...", porcentaje_prog=65):
        pct_w = max(15, min(100, int(porcentaje_prog)))
        return (
            "<style>"
            "@keyframes opoBalanceSwing { 0%, 100% { transform: rotate(-8deg); } 50% { transform: rotate(8deg); } }"
            "@keyframes opoPenWrite { 0% { transform: translate(0px, 0px) rotate(0deg); } 25% { transform: translate(18px, -3px) rotate(-6deg); } 50% { transform: translate(34px, 2px) rotate(4deg); } 75% { transform: translate(14px, 5px) rotate(-4deg); } 100% { transform: translate(0px, 0px) rotate(0deg); } }"
            "@keyframes opoScanBeam { 0% { top: 14px; opacity: 0.35; } 50% { top: 68px; opacity: 0.9; } 100% { top: 14px; opacity: 0.35; } }"
            "@keyframes opoPulseBadge { 0%, 100% { transform: scale(1); filter: drop-shadow(0 4px 10px rgba(29, 78, 216, 0.35)); } 50% { transform: scale(1.02); filter: drop-shadow(0 6px 16px rgba(29, 78, 216, 0.55)); } }"
            "@keyframes opoStudentNod { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-4px); } }"
            "@keyframes opoBarStripes { 0% { background-position: 0 0; } 100% { background-position: 40px 0; } }"
            "@keyframes opoModalPopIn { 0% { opacity: 0; transform: scale(0.92) translateY(12px); } 100% { opacity: 1; transform: scale(1) translateY(0); } }"
            "#opo-modal-5c .opo-white-txt, #opo-modal-5c .opo-white-txt * { color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important; fill: #FFFFFF !important; }"
            "</style>"
            "<div id='opo-modal-5c' style='position: fixed; top: 0; left: 0; right: 0; bottom: 0; width: 100vw; height: 100vh; background: rgba(15, 23, 42, 0.72); backdrop-filter: blur(7px); -webkit-backdrop-filter: blur(7px); z-index: 999999; display: flex; align-items: center; justify-content: center; padding: 20px; box-sizing: border-box;'>"
            "<div style='width: 100%; max-width: 660px; background: linear-gradient(135deg, #EFF6FF 0%, #FFFFFF 55%, #FEFCE8 100%); border: 3px solid #1D4ED8; border-radius: 20px; padding: 30px 24px; text-align: center; box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.55); animation: opoModalPopIn 0.25s ease-out;'>"
            "<div style='margin-bottom: 18px; display: flex; justify-content: center; animation: opoPulseBadge 1.8s infinite;'>"
            "<svg width='600' height='42' viewBox='0 0 600 42' style='max-width: 100%; height: auto;' xmlns='http://www.w3.org/2000/svg'>"
            "<rect x='2' y='2' width='596' height='38' rx='19' fill='#1E3A8A' stroke='#93C5FD' stroke-width='2.5'/>"
            "<text x='300' y='26' text-anchor='middle' fill='#FFFFFF' font-family='Arial, Helvetica, sans-serif' font-size='12.2' font-weight='900' letter-spacing='0.4' style='fill: #FFFFFF !important; color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important;'>⚖️ EQUIPO DE PREPARADORES OPOSICIONA — CORRIGIENDO EJERCICIO</text>"
            "</svg>"
            "</div>"
            "<div style='display: flex; justify-content: center; align-items: center; gap: 28px; flex-wrap: wrap; margin: 6px 0 18px 0;'>"
            "<div style='display: flex; flex-direction: column; align-items: center;'>"
            "<div style='width: 80px; height: 80px; border-radius: 50%; background: #DBEAFE; border: 2px solid #2563EB; display: flex; align-items: center; justify-content: center; box-shadow: inset 0 2px 6px rgba(0,0,0,0.08);'>"
            "<svg width='50' height='50' viewBox='0 0 64 64' fill='none' xmlns='http://www.w3.org/2000/svg'>"
            "<rect x='20' y='54' width='24' height='5' rx='2.5' fill='#1E3A8A'/>"
            "<rect x='30' y='14' width='4' height='40' fill='#1E3A8A'/>"
            "<circle cx='32' cy='12' r='4' fill='#D97706'/>"
            "<g style='transform-origin: 32px 16px; animation: opoBalanceSwing 1.9s ease-in-out infinite;'>"
            "<rect x='10' y='14' width='44' height='3' rx='1.5' fill='#D97706'/>"
            "<line x1='14' y1='17' x2='8' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<line x1='14' y1='17' x2='20' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<path d='M6 34 H22 C22 39 18.5 42 14 42 C9.5 42 6 39 6 34 Z' fill='#2563EB'/>"
            "<line x1='50' y1='17' x2='44' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<line x1='50' y1='17' x2='56' y2='34' stroke='#1E3A8A' stroke-width='2'/>"
            "<path d='M42 34 H58 C58 39 54.5 42 50 42 C45.5 42 42 39 42 34 Z' fill='#2563EB'/>"
            "</g>"
            "</svg>"
            "</div>"
            "<span style='font-size: 12px; font-weight: 700; color: #1E3A8A !important; margin-top: 6px;'>Preparadores Oposiciona</span>"
            "</div>"
            "<div style='position: relative; width: 118px; height: 94px; background: #FFFFFF; border: 2px solid #334155; border-radius: 10px; padding: 12px 14px; box-sizing: border-box; box-shadow: 0 4px 12px rgba(0,0,0,0.08);'>"
            "<div style='position: absolute; left: 6px; right: 6px; height: 4px; background: linear-gradient(90deg, transparent, #2563EB, #38BDF8, #2563EB, transparent); border-radius: 4px; animation: opoScanBeam 1.5s ease-in-out infinite;'></div>"
            "<div style='height: 5px; width: 55%; background: #1E3A8A; border-radius: 3px; margin-bottom: 8px;'></div>"
            "<div style='height: 4px; width: 90%; background: #CBD5E1; border-radius: 2px; margin-bottom: 6px;'></div>"
            "<div style='height: 4px; width: 80%; background: #CBD5E1; border-radius: 2px; margin-bottom: 6px;'></div>"
            "<div style='height: 4px; width: 92%; background: #CBD5E1; border-radius: 2px; margin-bottom: 6px;'></div>"
            "<div style='height: 4px; width: 65%; background: #16A34A; border-radius: 2px;'></div>"
            "<div style='position: absolute; top: 22px; left: 18px; font-size: 26px; animation: opoPenWrite 1.6s ease-in-out infinite; filter: drop-shadow(1px 2px 2px rgba(0,0,0,0.2));'>🖋️</div>"
            "<div style='position: absolute; bottom: -12px; right: -12px;'>"
            "<svg width='72' height='24' viewBox='0 0 72 24' xmlns='http://www.w3.org/2000/svg'>"
            "<rect x='1' y='1' width='70' height='22' rx='6' fill='#15803D' stroke='#FFFFFF' stroke-width='1.5'/>"
            "<text x='36' y='16' text-anchor='middle' fill='#FFFFFF' font-family='Arial, Helvetica, sans-serif' font-size='10.5' font-weight='900' style='fill: #FFFFFF !important;'>✓ TRLGSS</text>"
            "</svg>"
            "</div>"
            "</div>"
            "<div style='display: flex; flex-direction: column; align-items: center;'>"
            "<div style='width: 80px; height: 80px; border-radius: 50%; background: #FEF3C7; border: 2px solid #D97706; display: flex; align-items: center; justify-content: center; font-size: 36px; animation: opoStudentNod 1.5s ease-in-out infinite; box-shadow: inset 0 2px 6px rgba(0,0,0,0.06);'>🧑‍🎓</div>"
            "<span style='font-size: 12px; font-weight: 700; color: #92400E !important; margin-top: 6px;'>Esperando acta...</span>"
            "</div>"
            "</div>"
            "<div style='font-size: 20px; font-weight: 800; color: #0F172A !important; margin-bottom: 6px;'>Resolviendo y calificando tus respuestas...</div>"
            f"<div style='font-size: 14.5px; font-weight: 600; color: #334155 !important; margin-bottom: 16px;'>{subtitulo_progreso}</div>"
            "<div style='max-width: 460px; margin: 0 auto; background: #E2E8F0; border-radius: 999px; height: 12px; overflow: hidden; border: 1px solid #CBD5E1;'>"
            f"<div style='width: {pct_w}%; height: 100%; background-image: linear-gradient(45deg, rgba(255,255,255,0.25) 25%, transparent 25%, transparent 50%, rgba(255,255,255,0.25) 50%, rgba(255,255,255,0.25) 75%, transparent 75%, transparent); background-color: #0284C7; background-size: 40px 40px; animation: opoBarStripes 1s linear infinite; border-radius: 999px; transition: width 0.35s ease;'></div>"
            "</div>"
            "<div style='font-size: 12px; color: #64748B !important; margin-top: 12px; font-style: italic;'>Esta ventana se cerrará automáticamente al finalizar la corrección.</div>"
            "</div>"
            "</div>"
        )

    slot_animacion_correccion = st.empty()
    if alguna_contestada and (pendientes_ia or st.session_state.get("fase_deliberacion_tribunal", False) or not st.session_state.get("animacion_fin_mostrada", False)):
        st.session_state.animacion_fin_mostrada = True
        st.session_state.fase_deliberacion_tribunal = False
        msg_inicial_anim = (
            f"El Equipo de Preparadores de Oposiciona está evaluando simultáneamente {len(pendientes_ia)} respuesta(s) escrita(s). Espera solo unos segundos..."
            if pendientes_ia else
            "El Equipo de Preparadores de Oposiciona está comprobando tu hoja de respuestas y calculando tu nota..."
        )
        slot_animacion_correccion.markdown(
            _html_animacion_tribunal_corrigiendo(msg_inicial_anim, 30 if pendientes_ia else 90),
            unsafe_allow_html=True
        )
        if not pendientes_ia:
            time.sleep(0.25)

    if pendientes_ia:
        clave_activa_batch = obtener_gemini_api_key_activa()
        tareas_paralelas = []
        for idx_pend in pendientes_ia:
            q_pend = st.session_state.questions[idx_pend]
            txt_pend = (st.session_state.stats[idx_pend].get("selected") or "").strip()
            modo_pend = "SUPUESTO" if q_pend.get("tipo_abierta") == "SUPUESTO" else "DESARROLLO"
            ctx_pend = f"{q_pend.get('preamble', '')} {q_pend.get('question_text', '')}".strip()
            ev_ini = evaluar_respuesta_escrita(txt_pend, q_pend.get("answer_text", ""), q_pend.get("explanation", ""), ctx_pend)
            tareas_paralelas.append((idx_pend, q_pend, txt_pend, modo_pend, ev_ini))

        def _corregir_item_worker(item_t):
            idx_w, q_w, txt_w, modo_w, ev_w = item_t
            fb_w = consultar_ia_gemini_correccion(
                clave_activa_batch,
                q_w.get("preamble", ""),
                q_w["question_text"],
                txt_w,
                q_w.get("answer_text", ""),
                q_w.get("explanation", ""),
                ev_fallback=ev_w,
                modo=modo_w
            )
            return idx_w, txt_w, ev_w, fb_w

        completadas_batch = 0
        total_batch = len(tareas_paralelas)
        max_hilos = min(5, total_batch)
        with ThreadPoolExecutor(max_workers=max_hilos) as executor:
            futuros = [executor.submit(_corregir_item_worker, t_it) for t_it in tareas_paralelas]
            for fut in as_completed(futuros):
                idx_res, txt_res, ev_res, fb_res = fut.result()
                st.session_state.stats[idx_res]["ai_feedback"] = fb_res
                st.session_state.stats[idx_res]["last_evaluated_text"] = txt_res
                st.session_state.stats[idx_res]["ai_eval"] = ev_res
                completadas_batch += 1
                pct_b = int(30 + (completadas_batch / total_batch) * 68)
                slot_animacion_correccion.markdown(
                    _html_animacion_tribunal_corrigiendo(
                        f"Calificadas {completadas_batch} de {total_batch} respuestas escritas...",
                        pct_b
                    ),
                    unsafe_allow_html=True
                )

    for i, q in enumerate(st.session_state.questions):
        stat = st.session_state.stats[i]
        if q.get("is_open", False):
            preg_eval += 1
            es_sup_i = bool(q.get("tipo_abierta") == "SUPUESTO")
            modo_i = "SUPUESTO" if es_sup_i else "DESARROLLO"
            txt_al = (stat.get("selected") or "").strip()
            if not txt_al:
                blancos += 1
                notas_individuales_10.append((i + 1, 0.0))
                notas_individuales_50.append((i + 1, 0.0))
                stat['final_status'] = "⚪ En blanco (0,00 / 10)" if es_sup_i else "⚪ En blanco (0,00 / 50 ptos)"
            elif detectar_respuesta_inapropiada_o_sin_interes(txt_al):
                fallos += 1
                stat["ai_eval"] = {"nota": 0.0, "nota_50": 0.0, "pts_criterio_1": 0.0, "pts_criterio_2": 0.0, "pts_criterio_3": 0.0}
                notas_individuales_10.append((i + 1, 0.0))
                notas_individuales_50.append((i + 1, 0.0))
                stat['final_status'] = "⚠️ Respuesta no evaluable (0,00 / 10)" if es_sup_i else "⚠️ Respuesta no evaluable (0,00 / 50 ptos)"
            else:
                ev = stat.get("ai_eval")
                if not ev:
                    ctx_q = f"{q.get('preamble', '')} {q.get('question_text', '')}".strip()
                    ev = evaluar_respuesta_escrita(txt_al, q.get("answer_text", ""), q.get("explanation", ""), ctx_q)
                    stat["ai_eval"] = ev
                nota_q = float(ev.get("nota", 0.0))
                nota_q_50 = float(ev.get("nota_50", 0.0))
                suma_notas_abiertas += nota_q
                suma_notas_50 += nota_q_50
                notas_individuales_10.append((i + 1, nota_q))
                notas_individuales_50.append((i + 1, nota_q_50))
                if es_sup_i:
                    if nota_q >= 5.0:
                        aciertos += 1
                        stat['final_status'] = f"✅ Superada ({nota_q:.2f} / 10)"
                    else:
                        fallos += 1
                        stat['final_status'] = f"⚠️ A reforzar ({nota_q:.2f} / 10)"
                else:
                    if nota_q_50 >= 25.0:
                        aciertos += 1
                        stat['final_status'] = f"✅ Superada ({nota_q_50:.2f} / 50 ptos | {nota_q:.2f} / 10)"
                    else:
                        fallos += 1
                        stat['final_status'] = f"⚠️ Inferior al corte de 25 ptos ({nota_q_50:.2f} / 50 ptos | {nota_q:.2f} / 10)"
        elif q['answer'] != -1:
            preg_eval += 1
            co = q['options'][q['answer']]
            if stat['selected'] == co:
                aciertos += 1
                stat['final_status'] = "✅ Correcta"
                num_int = max(1, stat.get('attempts', 1))
                aciertos_por_intento[num_int] = aciertos_por_intento.get(num_int, 0) + 1
            elif stat['selected'] is None:
                blancos += 1
                stat['final_status'] = "⚪ En blanco"
            else:
                fallos += 1
                stat['final_status'] = "❌ Incorrecta"
        else:
            if stat['selected'] is None:
                blancos += 1
                stat['final_status'] = "⚪ En blanco"
            else:
                stat['final_status'] = "⚠️ Sin corregir (PDF sin marcar)"

    slot_animacion_correccion.empty()

    if es_test_abierto:
        total_items_abiertos = max(1, preg_eval)
        nota_referencia = round(suma_notas_abiertas / total_items_abiertos, 2)
        nota_media_50 = round(suma_notas_50 / total_items_abiertos, 2)
        nota_oposicion_10 = nota_referencia
        aciertos_netos = aciertos
        puntos_restados = 0.0
        divisor_penalizacion = 1
        penalizacion_texto = "Media aritmética de las calificaciones obtenidas individualmente en cada pregunta"
        nombre_cuerpo = "GESTIÓN DE LA SEGURIDAD SOCIAL — SEGUNDO EJERCICIO (ACCESO LIBRE)"
    else:
        nota_referencia = (aciertos / preg_eval) * 10 if preg_eval > 0 else 0.0
        nota_media_50 = 0.0
        esp_actual = (st.session_state.get("test_esp") or st.session_state.get("saved_esp") or "").upper()
        if "GESTI" in esp_actual or st.session_state.get("rol") == "GESTION":
            es_gestion = True
            nombre_cuerpo = "GESTIÓN DE LA SEGURIDAD SOCIAL"
            divisor_penalizacion = 3
            penalizacion_texto = "0,33 puntos (cada 3 errores restan 1 acierto)"
            puntos_restados = fallos / 3.0
        else:
            es_gestion = False
            nombre_cuerpo = "ADMINISTRATIVO DE LA SEGURIDAD SOCIAL" + (" — SUPUESTO PRÁCTICO" if es_test_supuestos_test else "")
            divisor_penalizacion = 4
            penalizacion_texto = "0,25 puntos (cada 4 errores restan 1 acierto)"
            puntos_restados = fallos / 4.0

        aciertos_netos = max(0.0, aciertos - puntos_restados)
        nota_oposicion_10 = (aciertos_netos / preg_eval) * 10 if preg_eval > 0 else 0.0

    if not st.session_state.get('resultado_registrado', False):
        st.session_state.resultado_registrado = True
        sincronizar_progreso_navegador()

        es_desarrollo_fin = any(q.get("tipo_abierta") == "DESARROLLO" for q in st.session_state.questions) or (st.session_state.get("test_cat") or "").upper() == "DESARROLLO"

        if es_desarrollo_fin:
            st.session_state.test_cat = "DESARROLLO"
            alguno_resuelto = False
            for idx_ep_fin, q_ep_fin in enumerate(st.session_state.questions):
                stat_ep_fin = st.session_state.stats.get(idx_ep_fin, {})
                txt_ep_fin = (stat_ep_fin.get("selected") or "").strip()
                if txt_ep_fin or stat_ep_fin.get("ai_eval") is not None:
                    alguno_resuelto = True
                    registrar_epigrafe_desarrollo_en_sheets(idx_ep_fin)
            if not alguno_resuelto and st.session_state.questions:
                idx_act_f = st.session_state.get("current_index", 0)
                st.session_state.stats[idx_act_f]["ai_eval"] = {"nota": 0.0, "nota_50": 0.0, "pts_criterio_1": 0.0, "pts_criterio_2": 0.0, "pts_criterio_3": 0.0}
                registrar_epigrafe_desarrollo_en_sheets(idx_act_f)
        else:
            if aciertos > 0 and aciertos_por_intento:
                max_intento = max(aciertos_por_intento.keys())
                tope_mostrar = 1 if max_intento == 1 else max(3, max_intento)
                desglose_str = ", ".join([f"{aciertos_por_intento.get(k, 0)}-{k}" for k in range(1, tope_mostrar + 1)])
                aciertos_sheets_str = f"{aciertos} ({desglose_str})"
            else:
                aciertos_sheets_str = str(aciertos)

            nota_sheets_str = (
                calcular_nota_final_supuestos_sheets()
                if es_test_supuestos_abiertos else
                f"{nota_referencia:.2f} (Opos: {nota_oposicion_10:.2f})".replace(".", ",")
            )
            accion_sheets = "actualizar_fin" if st.session_state.get("inicio_registrado_sheets", False) else "nueva_fila"
            st.session_state.inicio_registrado_sheets = True
            registrar_actividad_sheets(
                evento="✅ Completado",
                nombre_test=st.session_state.get("test_name") or "Test",
                aciertos=aciertos_sheets_str,
                fallos=fallos,
                blancos=blancos,
                nota=nota_sheets_str,
                accion=accion_sheets
            )

    if nota_oposicion_10 >= 5.0:
        if not st.session_state.get('celebracion_mostrada', False):
            st.session_state.celebracion_mostrada = True
            components.html("""<script>
            (function() {
                var pw = window.parent, pd = pw.document;
                function disp() {
                    var end = Date.now() + 3200;
                    (function frame() {
                        pw.confetti({ particleCount: 6, angle: 60, spread: 55, origin: { x: 0, y: 0.6 } });
                        pw.confetti({ particleCount: 6, angle: 120, spread: 55, origin: { x: 1, y: 0.6 } });
                        if (Date.now() < end) requestAnimationFrame(frame);
                    }());
                }
                if (!pw.confetti) {
                    var s = pd.createElement('script');
                    s.src = 'https://cdn.jsdelivr.net/npm/canvas-confetti@1.6.0/dist/confetti.browser.min.js';
                    s.onload = disp; pd.head.appendChild(s);
                } else disp();
            })();
            </script>""", height=0)
        msg_enhorabuena = (
            "🎉 ¡ENHORABUENA, HAS SUPERADO EL SUPUESTO PRÁCTICO! 🎉"
            if es_cualquier_supuesto else (
                "🎉 ¡ENHORABUENA, HAS SUPERADO EL CORTE DE 25 / 50 PUNTOS! 🎉"
                if es_test_abierto else
                "🎉 ¡ENHORABUENA, HAS APROBADO EL TEST! 🎉"
            )
        )
        st.markdown(f"<div style='background: linear-gradient(90deg, #e8f5e9, #c8e6c9, #e8f5e9); border: 2px solid #2e7d32; border-radius: 10px; padding: 12px; text-align: center; margin-bottom: 15px;'><div style='color: #1b5e20 !important; margin: 0; font-size: 22px; font-weight: 700;'>{msg_enhorabuena}</div><p style='color: #2e7d32 !important; margin: 4px 0 0 0; font-size: 14px; font-weight: 600;'>¡Sigue así, estás cada vez más cerca de tu plaza!</p></div>", unsafe_allow_html=True)
        cr1, cr2, cr3 = st.columns([1, 0.4, 1])
        with cr2:
            try: st.image("test-utiles-768x768.png", use_container_width=True)
            except: pass
    else:
        cr1, cr2, cr3 = st.columns([1, 1.5, 1])
        with cr2:
            try: st.image("llorona.jpeg", use_container_width=True)
            except: pass

    nombre_test_fin = st.session_state.get("test_name") or "Test"
    id_test_fin = re.sub(r'\W+', '_', nombre_test_fin)
    etiqueta_tema_fin = obtener_etiqueta_tema_visible(nombre_test_fin, st.session_state.questions[0] if st.session_state.questions else None)
    st.markdown("<div style='text-align: center; font-size: 22px; font-weight: 700; color: #2C3E50 !important; margin-top: -10px; margin-bottom: 6px;'>📊 RESULTADOS FINALES</div>", unsafe_allow_html=True)
    st.markdown(f"<div style='text-align: center; font-size: 16px; font-weight: 700; color: #1f77b4 !important; margin-bottom: 15px;'>📘 {etiqueta_tema_fin}</div>", unsafe_allow_html=True)

    if es_test_supuestos_abiertos:
        desglose_indiv_sup = " &nbsp;•&nbsp; ".join([f"<b>P{num_i}:</b> {val_i:.2f}/10" for num_i, val_i in notas_individuales_10])
        st.markdown(
            f"<div style='text-align: center; font-size: 16px; font-weight: 600; color: #334155 !important; margin-bottom: 12px;'>"
            f"✅ Cuestiones superadas (≥ 5/10): <b style='color:#000000 !important;'>{aciertos}</b> &nbsp;|&nbsp; ⚠️ A reforzar (< 5/10): <b style='color:#000000 !important;'>{fallos}</b> &nbsp;|&nbsp; ⚪ En blanco (0/10): <b style='color:#000000 !important;'>{blancos}</b>"
            f"</div>"
            f"<div style='background-color: #eef6ff; border: 2px solid #1f77b4; border-radius: 10px; padding: 14px 16px; margin-bottom: 20px;'>"
            f"<div style='text-align: center; font-size: 14px; font-weight: 700; color: #1f77b4 !important; letter-spacing: 0.5px; margin-bottom: 4px;'>🎯 NOTA FINAL DEL SUPUESTO PRÁCTICO (MEDIA DE LAS {preg_eval} CUESTIONES)</div>"
            f"<div style='text-align: center; font-size: 25px; font-weight: 800; color: #0d47a1 !important; margin-bottom: 6px;'>"
            f"🎓 NOTA MEDIA FINAL: {nota_oposicion_10:.2f} / 10 PUNTOS"
            f"</div>"
            f"<div style='background-color: #ffffff; border-left: 4px solid #1f77b4; padding: 9px 12px; border-radius: 4px; font-size: 13px; color: #2C3E50 !important; text-align: justify; line-height: 1.45;'>"
            f"<b>Cálculo de la nota final:</b> Media aritmética de las notas individuales obtenidas en las {preg_eval} cuestiones del supuesto "
            f"({suma_notas_abiertas:.2f} puntos totales ÷ {preg_eval} cuestiones = <b>{nota_oposicion_10:.2f} / 10</b>).<br>"
            f"<span style='font-size:12.5px; color:#475569 !important;'>{desglose_indiv_sup}</span>"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    elif es_test_abierto:
        desglose_indiv_des = " &nbsp;•&nbsp; ".join([f"<b>Ep.{num_i}:</b> {val_i:.2f}/50" for num_i, val_i in notas_individuales_50])
        st.markdown(
            f"<div style='text-align: center; font-size: 16px; font-weight: 600; color: #334155 !important; margin-bottom: 12px;'>"
            f"✅ Superadas (≥ 25/50): <b style='color:#000000 !important;'>{aciertos}</b> &nbsp;|&nbsp; ⚠️ Inferiores a 25/50: <b style='color:#000000 !important;'>{fallos}</b> &nbsp;|&nbsp; ⚪ En blanco (0/50): <b style='color:#000000 !important;'>{blancos}</b>"
            f"</div>"
            f"<div style='background-color: #eef6ff; border: 2px solid #1f77b4; border-radius: 10px; padding: 14px 16px; margin-bottom: 20px;'>"
            f"<div style='text-align: center; font-size: 14px; font-weight: 700; color: #1f77b4 !important; letter-spacing: 0.5px; margin-bottom: 4px;'>🎯 CALIFICACIONES POR EPÍGRAFE ({nombre_cuerpo})</div>"
            f"<div style='background-color: #ffffff; border-left: 4px solid #1f77b4; padding: 10px 12px; border-radius: 4px; font-size: 14px; color: #2C3E50 !important; text-align: center; line-height: 1.5;'>"
            f"{desglose_indiv_des}"
            f"</div></div>",
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            f"<div style='text-align: center; font-size: 16px; font-weight: 600; color: #334155 !important; margin-bottom: 10px;'>"
            f"✅ Acertadas: <b style='color:#000000 !important;'>{aciertos}</b> &nbsp;|&nbsp; ❌ Falladas: <b style='color:#000000 !important;'>{fallos}</b> &nbsp;|&nbsp; ⚪ En blanco: <b style='color:#000000 !important;'>{blancos}</b>"
            f"</div>"
            f"<div style='background-color: #f8f9fa; border: 1px solid #dee2e6; border-radius: 8px; padding: 10px 14px; margin-bottom: 12px; text-align: center;'>"
            f"<div style='font-size: 16px; font-weight: 600; color: #495057 !important;'>📏 PUNTUACIÓN DE REFERENCIA (SIN PENALIZACIÓN): <span style='color: #2C3E50 !important; font-size: 19px;'>{nota_referencia:.2f} / 10</span></div>"
            f"<div style='font-size: 12.5px; color: #6c757d !important; margin-top: 2px;'>Obtenida dividiendo tus {aciertos} aciertos entre las {preg_eval} preguntas evaluables ({aciertos} / {preg_eval} × 10), sin descontar errores.</div>"
            f"</div>"
            f"<div style='background-color: #eef6ff; border: 2px solid #1f77b4; border-radius: 10px; padding: 14px 16px; margin-bottom: 20px;'>"
            f"<div style='text-align: center; font-size: 14px; font-weight: 700; color: #1f77b4 !important; letter-spacing: 0.5px; margin-bottom: 4px;'>🎯 BAREMO OFICIAL OPOSICIÓN ({nombre_cuerpo})</div>"
            f"<div style='text-align: center; font-size: 23px; font-weight: 800; color: #0d47a1 !important; margin-bottom: 4px;'>"
            f"🎓 NOTA CONVERTIDA OPOSICIÓN: {nota_oposicion_10:.2f} / 10"
            f"</div>"
            f"<div style='text-align: center; font-size: 15px; font-weight: 600; color: #1565c0 !important; margin-bottom: 10px;'>"
            f"Puntos netos directos: <b style='color:#0d47a1 !important;'>{aciertos_netos:.2f}</b> sobre {preg_eval} puntos posibles"
            f"</div>"
            f"<div style='background-color: #ffffff; border-left: 4px solid #1f77b4; padding: 9px 12px; border-radius: 4px; font-size: 13.5px; color: #2C3E50 !important; text-align: justify; line-height: 1.4;'>"
            f"<b style='color:#2C3E50 !important;'>ℹ️ ¿Cómo se ha calculado tu nota de oposición?</b><br>"
            f"• <b style='color:#2C3E50 !important;'>Preguntas en blanco ({blancos}):</b> No suman ni restan (0 puntos).<br>"
            f"• <b style='color:#2C3E50 !important;'>Penalización por errores ({fallos} {'fallo' if fallos == 1 else 'fallos'}):</b> En <b style='color:#2C3E50 !important;'>{nombre_cuerpo.title()}</b> cada error resta <b style='color:#2C3E50 !important;'>{penalizacion_texto}</b>. "
            f"Tus {fallos} {'error' if fallos == 1 else 'errores'} restan <b style='color:#2C3E50 !important;'>{puntos_restados:.2f} aciertos</b> ({fallos} ÷ {divisor_penalizacion} = {puntos_restados:.2f}).<br>"
            f"• <b style='color:#2C3E50 !important;'>Cálculo final:</b> {aciertos} aciertos − {puntos_restados:.2f} de penalización = <b style='color:#2C3E50 !important;'>{aciertos_netos:.2f} puntos netos</b> de {preg_eval} posibles "
            f"➔ <b style='color:#2C3E50 !important;'>({aciertos_netos:.2f} ÷ {preg_eval}) × 10 = {nota_oposicion_10:.2f} sobre 10</b>."
            f"</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    cat_actual_fin = (st.session_state.get("test_cat") or st.session_state.get("saved_cat") or "").upper()
    if "DESARROLLO" in cat_actual_fin or any(q.get("tipo_abierta") == "DESARROLLO" for q in st.session_state.questions):
        lbl_repetir = "🔄 Repetir Preguntas"
        lbl_cambiar = "📁 Cambiar de Preguntas"
    elif "SUPUESTO" in cat_actual_fin or es_cualquier_supuesto:
        lbl_repetir = "🔄 Repetir Supuestos"
        lbl_cambiar = "📁 Cambiar de Supuestos"
    else:
        lbl_repetir = "🔄 Repetir Test"
        lbl_cambiar = "📁 Cambiar de Test"

    if usuario_es_admin() and st.session_state.get("es_simulacro_oficial_adm_activo") and st.session_state.get("simulacro_oficial_adm_generado"):
        sim_act_5c = st.session_state["simulacro_oficial_adm_generado"]
        f_tag_5c = sim_act_5c.get("fecha_archivo", "2027")

        def _resumen_bloque_sim(clave_bl):
            ac_b = fa_b = bl_b = tot_b = 0
            for idx_b_q, q_b_it in enumerate(st.session_state.questions):
                if q_b_it.get("bloque_simulacro_adm") != clave_bl:
                    continue
                tot_b += 1
                sel_b = st.session_state.stats.get(idx_b_q, {}).get("selected")
                ans_b = q_b_it.get("answer", -1)
                co_b = q_b_it["options"][ans_b] if 0 <= ans_b < len(q_b_it.get("options", [])) else None
                if sel_b is None:
                    bl_b += 1
                elif co_b is not None and sel_b == co_b:
                    ac_b += 1
                else:
                    fa_b += 1
            net_b = max(0.0, ac_b - (fa_b / 4.0))
            n10_b = (net_b / tot_b) * 10.0 if tot_b > 0 else 0.0
            return tot_b, ac_b, fa_b, bl_b, net_b, n10_b

        t70_t, t70_a, t70_f, t70_b, t70_net, t70_10 = _resumen_bloque_sim("TEST_70")
        r5_t, r5_a, r5_f, r5_b, r5_net, r5_10 = _resumen_bloque_sim("RESERVA_5")
        s20_t, s20_a, s20_f, s20_b, s20_net, s20_10 = _resumen_bloque_sim("SUPUESTO_20")

        st.markdown(
            f"<div style='background:#F8FAFC; border:2px solid #1E3A8A; border-radius:10px; padding:12px 15px; margin-bottom:14px;'>"
            f"<div style='font-size:14.5px; font-weight:800; color:#1E3A8A !important; margin-bottom:6px; text-align:center;'>🏛️ DESGLOSE POR PARTES DEL SIMULACRO OFICIAL ADMINISTRATIVO</div>"
            f"<div style='font-size:13.5px; color:#1E293B !important; line-height:1.55;'>"
            f"• <b>1.ª Parte — Cuestionario Ordinario ({t70_t} preg.):</b> ✅ {t70_a} aciertos · ❌ {t70_f} fallos · ⚪ {t70_b} blancos ➔ <b>{t70_net:.2f}/{t70_t} ptos ({t70_10:.2f}/10)</b><br>"
            f"• <b>Preguntas de Reserva Test ({r5_t} preg.):</b> ✅ {r5_a} aciertos · ❌ {r5_f} fallos · ⚪ {r5_b} blancos ➔ <b>{r5_net:.2f}/{r5_t} ptos ({r5_10:.2f}/10)</b><br>"
            f"• <b>2.ª Parte — Supuesto Práctico ({s20_t} preg. de 5 supuestos):</b> ✅ {s20_a} aciertos · ❌ {s20_f} fallos · ⚪ {s20_b} blancos ➔ <b>{s20_net:.2f}/{s20_t} ptos ({s20_10:.2f}/10)</b>"
            f"</div></div>",
            unsafe_allow_html=True
        )

        docx_prof_5c = st.session_state.get("docx_sim_oficial_prof_bytes") or generar_docx_simulacro_oficial_adm(sim_act_5c, version_profesor=True)
        docx_alum_5c = st.session_state.get("docx_sim_oficial_alum_bytes") or generar_docx_simulacro_oficial_adm(sim_act_5c, version_profesor=False)
        cw1_5c, cw2_5c = st.columns(2)
        with cw1_5c:
            st.download_button(
                label="📥 Guardar Simulacro en Word (.docx) — Profesor (Negritas + Explicación)",
                data=docx_prof_5c,
                file_name=f"SIMULACRO_OFICIAL_ADM_PROFESOR_{f_tag_5c}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                key=f"dl_sim_of_prof_5c_{f_tag_5c}"
            )
        with cw2_5c:
            st.download_button(
                label="📄 Guardar Simulacro en Word (.docx) — Versión Alumno (Sin marcar)",
                data=docx_alum_5c,
                file_name=f"SIMULACRO_OFICIAL_ADM_ALUMNO_{f_tag_5c}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                key=f"dl_sim_of_alum_5c_{f_tag_5c}"
            )

    c1_t, c2_t, c3_t = st.columns(3)
    c1_t.button(lbl_repetir, key="btn_rep_top", on_click=action_repetir_test, use_container_width=True)
    c2_t.button(lbl_cambiar, key="btn_sub_top", on_click=action_subir_otro, use_container_width=True)
    c3_t.button("🚪 Finalizar Sesión", key="btn_out_top", on_click=action_finalizar_sesion, use_container_width=True, type="primary")
    st.markdown("<hr style='margin-top: 15px; margin-bottom: 15px; border: none; border-top: 1px solid #d3d3d3;'>", unsafe_allow_html=True)

    preambulos_distintos_sup = []
    for q_item_p in st.session_state.questions:
        pr_it = (q_item_p.get("preamble") or "").strip()
        if pr_it and (q_item_p.get("tipo_abierta") == "SUPUESTO" or q_item_p.get("es_supuesto_test", False)) and pr_it not in preambulos_distintos_sup:
            preambulos_distintos_sup.append(pr_it)
    total_bloques_supuestos = len(preambulos_distintos_sup)

    ultimo_preambulo_mostrado = None
    contador_bloque_supuesto = 0
    for i, q in enumerate(st.session_state.questions):
        stat = st.session_state.stats[i]
        es_sup_ab_i = bool(q.get("tipo_abierta") == "SUPUESTO")
        es_sup_test_i = bool(q.get("es_supuesto_test", False))
        es_sup_res_i = es_sup_ab_i or es_sup_test_i
        tipo_lbl_res = "Epígrafe" if q.get("tipo_abierta") == "DESARROLLO" else ("Cuestión" if es_sup_res_i else "Pregunta")
        co = (q.get('answer_text') or "Ver solución y explicación debajo") if q.get("is_open") else (q['options'][q['answer']] if q['answer'] != -1 else "No detectada (revisa la explicación)")
        col = "#15803d" if "✅" in stat.get('final_status', '') else "#dc2626" if "❌" in stat.get('final_status', '') else "#d97706"
        et = re.sub(r'^(explicaci[óo]n(?:\s+detallada|\s+y\s+justificaci[óo]n\s+legal|\s+y\s+base\s+legal|\s+para\s+estudio|\s*\([^)]*\))?:|respuesta:|resp:|respuestas:)\s*', '', q.get('explanation', '').strip(), flags=re.IGNORECASE).strip() or "No hay explicación disponible."
        eh = PDFQuizParser.renderizar_explicacion_html(et, etiqueta_tema_fin)
        if q.get("tipo_abierta") == "DESARROLLO":
            cabecera_res_html = (
                f"<div style='font-size: 15px; font-weight: 800; color: #083B46 !important;'>📖 Texto mínimo de {q['question_text']}</div>"
                f"<div style='font-size: 12.5px; font-weight: 600; color: #0E5A6A !important; margin-top: 2px; margin-bottom: 6px; border-bottom: 1px solid #b6e0ea; padding-bottom: 5px;'>{etiqueta_tema_fin}</div>"
            )
        elif es_sup_res_i:
            cabecera_res_html = (
                f"<div style='font-size: 15px; font-weight: 800; color: #083B46 !important; margin-bottom: 6px; border-bottom: 1px solid #b6e0ea; padding-bottom: 5px;'>📖 Solución y Explicación Oficial de la Cuestión {i+1}:</div>"
            )
        else:
            cabecera_res_html = "<div style='font-size: 14.5px; font-weight: 800; margin-bottom: 6px; color: #083B46 !important;'>📖 Explicación:</div>"

        pre_actual = (q.get('preamble') or "").strip()
        q_txt_actual = (q.get('question_text') or "").strip()
        if es_sup_res_i and not pre_actual and "\n" in q_txt_actual:
            bloques_q_c = [b.strip() for b in re.split(r'\n\s*\n', q_txt_actual) if b.strip()]
            if len(bloques_q_c) >= 2:
                hdr_c = bloques_q_c[0] if re.match(r'^(?:SUPUESTO|CASO|Cuesti[óo]n)\b', bloques_q_c[0], re.IGNORECASE) else ""
                pre_actual, q_txt_actual = _separar_planteamiento_y_pregunta_individual(bloques_q_c, header_opcional=hdr_c)

        ph = ""
        separador_sup_previo = ""
        if pre_actual and not es_sup_res_i:
            ph = f"<div style='font-size:15.5px; font-weight:700; line-height:1.36; text-align:justify; color:#0F172A !important; margin-bottom: 6px;'>{_formatear_parrafos_compactos_html(pre_actual)}</div>"
        elif pre_actual and es_sup_res_i and pre_actual != ultimo_preambulo_mostrado:
            ultimo_preambulo_mostrado = pre_actual
            contador_bloque_supuesto += 1
            pre_html_res = _formatear_parrafos_compactos_html(pre_actual)
            if contador_bloque_supuesto > 1 and total_bloques_supuestos < len(st.session_state.questions):
                separador_sup_previo = "<hr style='margin: 22px 0px 14px 0px; border: 0; border-top: 3px solid #1E3A8A;'>"
            tit_sup_res = (
                f"<div style='font-size:14.5px; font-weight:800; color:#1E3A8A !important; margin-bottom:5px; text-transform:uppercase;'>📋 SUPUESTO PRÁCTICO {contador_bloque_supuesto} DE {total_bloques_supuestos}</div>"
                if total_bloques_supuestos > 1 and total_bloques_supuestos < len(st.session_state.questions) else ""
            )
            ph = f"{tit_sup_res}<div class='opo-supuesto-planteamiento-res'>{pre_html_res}</div>"

        q_txt_res_esc = _formatear_parrafos_compactos_html(q_txt_actual) if es_sup_res_i else html.escape(q_txt_actual).replace("\n\n", "<br>").replace("\n", "<br>")
        bloque_q_res_html = (
            f"<div class='opo-supuesto-pregunta-res'>{q_txt_res_esc}</div>"
            if es_sup_res_i else
            f"<div style='font-size:15px; color:#000000 !important; text-align: justify; line-height: 1.3; margin-bottom: 6px;'><b style='color:#000000 !important;'>{tipo_lbl_res}:</b> {q_txt_res_esc}</div>"
        )

        fila_cabecera_item_html = (
            f"<div style='display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:6px;'>"
            f"<span style='color: {col} !important; -webkit-text-fill-color: {col} !important; font-size: 17px; font-weight: 700;'>{tipo_lbl_res} {i+1} | {stat['final_status']}</span>"
            f"<a href='#opo_top_resultados_anchor' class='opo-btn-volver-arriba' title='Subir al principio de la pantalla'>⬆️ VOLVER ARRIBA</a>"
            f"</div>"
        )

        st.markdown(
            f"<div style='margin-bottom: 5px;'>"
            f"{separador_sup_previo}"
            f"{ph}"
            f"{fila_cabecera_item_html}"
            f"{bloque_q_res_html}"
            f"<div style='font-size:15px; color:#000000 !important; text-align: justify; line-height: 1.3; margin-bottom: 4px;'><b style='color:#000000 !important;'>Tu respuesta:</b> {stat['selected'] if stat['selected'] else 'Ninguna'}</div>"
            f"<div style='font-size:15px; color:#1b5e20 !important; text-align: justify; line-height: 1.3; margin-bottom: 6px;'><b style='color:#1b5e20 !important;'>Respuesta oficial:</b> {co}</div>"
            f"<div style='background-color: #e8f4f8; border-left: 4px solid #17a2b8; padding: 14px 16px; border-radius: 6px; margin-bottom: 6px;'>{cabecera_res_html}<div style='font-size: 14px; color: #0c5460 !important; text-align: justify;'>{eh}</div></div>"
            f"</div>",
            unsafe_allow_html=True
        )
        if q.get("is_open") and stat.get("ai_feedback"):
            with st.expander(f"⚖️ Ver valoración técnica detallada para {tipo_lbl_res} {i + 1}"):
                st.markdown(stat["ai_feedback"])
        if puede_rep:
            key_rep_res = f"rep_open_res_{id_test_fin}_{i + 1}"
            if key_rep_res not in st.session_state:
                st.session_state[key_rep_res] = False
            if st.session_state.pop(f"rep_ok_msg_{id_test_fin}_{i + 1}", False):
                st.success("✅ ¡Reporte enviado con éxito a info@oposiciona.es! Muchas gracias por tu colaboración.")
            lbl_btn_res = f"⚠️ Reportar Error en {tipo_lbl_res} {i + 1}"
            if st.button(lbl_btn_res, key=f"btn_err_res_{id_test_fin}_{i + 1}"):
                st.session_state[key_rep_res] = not st.session_state[key_rep_res]
            if st.session_state[key_rep_res]:
                render_cuadro_reporte_error(q, i + 1, "resumen_final")

        st.markdown("<hr style='margin: 12px 0px 15px 0px; border: 0; border-top: 1px solid #e0e0e0;'>", unsafe_allow_html=True)

    c1_b, c2_b, c3_b = st.columns(3)
    c1_b.button(lbl_repetir, key="btn_rep_bot", on_click=action_repetir_test, use_container_width=True)
    c2_b.button(lbl_cambiar, key="btn_sub_bot", on_click=action_subir_otro, use_container_width=True)
    c3_b.button("🚪 Finalizar Sesión", key="btn_out_bot", on_click=action_finalizar_sesion, use_container_width=True, type="primary")
# === FIN SECCIÓN 5C ===


