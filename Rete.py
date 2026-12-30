from datetime import date

import streamlit as st

# Configuración de página adaptable a móviles
st.set_page_config(page_title="Calculadora Retenciones", page_icon="🧮", layout="centered")

# ==========================================
# PARÁMETROS POR AÑO (lo único que se actualiza cada enero)
# ==========================================
# tabla_383: (desde UVT, hasta UVT, tarifa marginal, UVT fijas que se suman)
PARAMETROS = {
    2026: {
        "uvt": 52374,               # Resolución DIAN 000238 de 2025
        "smmlv": 1750905,
        "tope_exenta_25": 790,      # UVT anuales, art. 206 num. 10 ET
        "tope_global": 1340,        # UVT anuales, art. 336 ET
        "tabla_383": [
            (0, 95, 0.00, 0),
            (95, 150, 0.19, 0),
            (150, 360, 0.28, 10),
            (360, 640, 0.33, 69),
            (640, 945, 0.35, 162),
            (945, 2300, 0.37, 268),
            (2300, float("inf"), 0.39, 770),
        ],
    },
    2027: {
        "uvt": 55673,               # Resolución DIAN 000045 de 2026
        "smmlv": 1927746,           # Decreto 1985 de 2026
        "tope_exenta_25": 630,      # Ley 2646 de 2026
        "tope_global": 1180,        # Ley 2646 de 2026
        "tabla_383": [              # Ley 2646 de 2026
            (0, 65, 0.00, 0),
            (65, 95, 0.09, 0),
            (95, 150, 0.19, 3),
            (150, 360, 0.28, 13),
            (360, 640, 0.33, 72),
            (640, 945, 0.35, 164),
            (945, 2300, 0.37, 271),
            (2300, float("inf"), 0.39, 772),
        ],
    },
}

BASE_SERVICIOS_UVT = 2   # Decreto 572 de 2025
BASE_COMPRAS_UVT = 10    # Decreto 572 de 2025

# Topes mensuales del art. 387 ET (UVT)
TOPE_DEPENDIENTES_UVT = 32
TOPE_VIVIENDA_UVT = 100
TOPE_PREPAGADA_UVT = 16
TOPE_VOLUNTARIOS_UVT_ANUAL = 3800

# Opciones de manifestación del contratista (Decreto 2231 de 2023)
SIN_COSTOS = "Declaró por escrito que NO tomará costos y gastos"
SIN_MANIFESTACION = "No ha manifestado nada"
CON_COSTOS = "Pidió que SÍ se le apliquen costos y gastos"


# ==========================================
# FUNCIONES DE CÁLCULO
# ==========================================
def pesos(valor):
    return f"${valor:,.0f}"


def aportes_obligatorios(ingreso_mes, smmlv):
    """Salud 12,5 % + pensión 16 % + Fondo de Solidaridad, sobre el 40 % del ingreso."""
    if ingreso_mes <= 0:
        return 0.0
    ibc = min(max(ingreso_mes * 0.40, smmlv), 25 * smmlv)
    salarios = ibc / smmlv
    if salarios < 4:
        fsp = 0.0
    elif salarios < 16:
        fsp = 0.010
    elif salarios < 17:
        fsp = 0.012
    elif salarios < 18:
        fsp = 0.014
    elif salarios < 19:
        fsp = 0.016
    elif salarios < 20:
        fsp = 0.018
    else:
        fsp = 0.020
    return min(ibc * (0.125 + 0.16 + fsp), ingreso_mes)


def retencion_tabla_383(base_uvt, tabla):
    """Devuelve (retención en UVT, tarifa marginal)."""
    for desde, hasta, tarifa, fijo in tabla:
        if base_uvt <= hasta:
            return max(base_uvt - desde, 0) * tarifa + fijo, tarifa


def calcular_383(ingreso_mes, aportes, tiene_dependientes, vivienda, prepagada,
                 voluntarios, aplica_exenta_25, p, usado_25=None, usado_global=None):
    """Depura un mes de ingreso y aplica la tabla del art. 383 ET.

    Si usado_25 y usado_global son None, los topes anuales se dividen en 12.
    Si traen valores, se usa el cupo anual que queda disponible.
    """
    uvt = p["uvt"]
    if usado_25 is None:
        cupo_25 = p["tope_exenta_25"] * uvt / 12
        cupo_global = p["tope_global"] * uvt / 12
    else:
        cupo_25 = max(p["tope_exenta_25"] * uvt - usado_25, 0)
        cupo_global = max(p["tope_global"] * uvt - usado_global, 0)

    neto = max(ingreso_mes - aportes, 0)

    dependientes = min(ingreso_mes * 0.10, TOPE_DEPENDIENTES_UVT * uvt) if tiene_dependientes else 0.0
    vivienda = min(vivienda, TOPE_VIVIENDA_UVT * uvt)
    prepagada = min(prepagada, TOPE_PREPAGADA_UVT * uvt)
    voluntarios = min(voluntarios, ingreso_mes * 0.30, TOPE_VOLUNTARIOS_UVT_ANUAL * uvt / 12)

    otras = dependientes + vivienda + prepagada + voluntarios
    exenta_25 = min(max(neto - otras, 0) * 0.25, cupo_25) if aplica_exenta_25 else 0.0

    limite = min(neto * 0.40, cupo_global)
    beneficios = min(otras + exenta_25, limite)

    base = neto - beneficios
    base_uvt = base / uvt
    rete_uvt, tarifa = retencion_tabla_383(base_uvt, p["tabla_383"])

    return {
        "neto": neto, "dependientes": dependientes, "vivienda": vivienda,
        "prepagada": prepagada, "voluntarios": voluntarios, "exenta_25": exenta_25,
        "solicitado": otras + exenta_25, "limite": limite, "beneficios": beneficios,
        "base": base, "base_uvt": base_uvt, "tarifa": tarifa,
        "retencion": round(rete_uvt * uvt),
    }


# Inicializar los estados de sesión para ambas calculadoras de forma independiente
if "items_servicios" not in st.session_state:
    st.session_state.items_servicios = []
if "items_compras" not in st.session_state:
    st.session_state.items_compras = []

st.title("🧮 Calculadora de Retenciones Express")
st.write("Suma de forma independiente tus compras, servicios y honorarios para evaluar si aplican retención individualmente.")

st.markdown("---")

# ==========================================
# SECCIÓN 1: AÑO Y SELECCIÓN DEL PROVEEDOR
# ==========================================
st.subheader("1. Información del Proveedor")

anios = sorted(PARAMETROS)
anio_actual = min(max(date.today().year, anios[0]), anios[-1])
anio = st.selectbox("Año del pago o abono en cuenta:", anios, index=anios.index(anio_actual), key="anio")
p = PARAMETROS[anio]
VALOR_UVT = p["uvt"]
st.caption(f"UVT {anio}: {pesos(VALOR_UVT)}")

perfil_proveedor = st.selectbox(
    "Tipo de proveedor que emite la cuenta/factura:",
    ["Persona Jurídica", "Persona Natural - Declarante", "Persona Natural - NO Declarante"],
    key="perfil",
)
es_natural = perfil_proveedor != "Persona Jurídica"
es_no_declarante = perfil_proveedor == "Persona Natural - NO Declarante"

st.markdown("---")

# ==========================================
# SECCIÓN 2: CALCULADORA DE SERVICIOS
# ==========================================
st.subheader("🛠️ Calculadora de Servicios")
st.caption("Agrega aquí la mano de obra, mantenimientos, reparaciones, etc. "
           "Si la persona se acoge al artículo 383, usa la sección de abajo y no lo repitas aquí.")

with st.form("form_servicios", clear_on_submit=True):
    col_desc_s, col_val_s = st.columns([2, 1])
    with col_desc_s:
        desc_s = st.text_input("Descripción del servicio", placeholder="Ej. Mano de obra soplador", key="input_desc_s")
    with col_val_s:
        val_s = st.number_input("Valor ($)", min_value=0.0, step=10000.0, format="%.0f", key="input_val_s")

    btn_s = st.form_submit_button("➕ Agregar a Servicios")

if btn_s and val_s > 0:
    st.session_state.items_servicios.append({
        "descripcion": desc_s if desc_s else f"Servicio {len(st.session_state.items_servicios) + 1}",
        "valor": val_s
    })

# Mostrar y sumar servicios
total_servicios = 0.0
if st.session_state.items_servicios:
    for idx, item in enumerate(st.session_state.items_servicios):
        col_it_desc, col_it_val, col_it_del = st.columns([5, 3, 1])
        col_it_desc.write(f"• {item['descripcion']}")
        col_it_val.write(pesos(item["valor"]))
        if col_it_del.button("❌", key=f"del_s_{idx}"):
            st.session_state.items_servicios.pop(idx)
            st.rerun()
        total_servicios += item["valor"]

    if st.button("🗑️ Limpiar Servicios", key="clear_s"):
        st.session_state.items_servicios = []
        st.rerun()

st.metric(label="Total Servicios Acumulado", value=pesos(total_servicios))

st.markdown("---")

# ==========================================
# SECCIÓN 3: CALCULADORA DE COMPRAS
# ==========================================
st.subheader("🛒 Calculadora de Compras")
st.caption("Agrega aquí los bienes físicos, materiales, repuestos o mercancía.")

with st.form("form_compras", clear_on_submit=True):
    col_desc_c, col_val_c = st.columns([2, 1])
    with col_desc_c:
        desc_c = st.text_input("Descripción del bien/repuesto", placeholder="Ej. Compra de empaques o zócalos", key="input_desc_c")
    with col_val_c:
        val_c = st.number_input("Valor ($)", min_value=0.0, step=10000.0, format="%.0f", key="input_val_c")

    btn_c = st.form_submit_button("➕ Agregar a Compras")

if btn_c and val_c > 0:
    st.session_state.items_compras.append({
        "descripcion": desc_c if desc_c else f"Compra {len(st.session_state.items_compras) + 1}",
        "valor": val_c
    })

# Mostrar y sumar compras
total_compras = 0.0
if st.session_state.items_compras:
    for idx, item in enumerate(st.session_state.items_compras):
        col_it_desc, col_it_val, col_it_del = st.columns([5, 3, 1])
        col_it_desc.write(f"• {item['descripcion']}")
        col_it_val.write(pesos(item["valor"]))
        if col_it_del.button("❌", key=f"del_c_{idx}"):
            st.session_state.items_compras.pop(idx)
            st.rerun()
        total_compras += item["valor"]

    if st.button("🗑️ Limpiar Compras", key="clear_c"):
        st.session_state.items_compras = []
        st.rerun()

st.metric(label="Total Compras Acumulado", value=pesos(total_compras))

st.markdown("---")

# ==========================================
# SECCIÓN 4: HONORARIOS / SERVICIOS PERSONALES (ART. 383 ET)
# ==========================================
st.subheader("👤 Contratistas - Artículo 383")

total_383 = 0.0
rete_383 = 0.0
fila_383 = None

if not es_natural:
    st.info("El artículo 383 solo aplica a personas naturales. Cambia el tipo de proveedor para usar esta sección.")
else:
    st.caption("Honorarios o servicios personales de una persona natural sin contrato laboral. "
               "Escribe los valores sin IVA y suma todos los pagos del mes a la misma persona.")

    total_383 = st.number_input("Valor total del pago ($)", min_value=0.0, step=100000.0, format="%.0f", key="v383_pago")
    meses = st.number_input("Meses de trabajo que cubre el pago", min_value=1, max_value=12, value=1, step=1, key="v383_meses",
                            help="Si pagas varios meses juntos, la retención se calcula por mes y luego se multiplica.")
    ingreso_mes = total_383 / meses

    manifestacion = st.radio("¿Qué manifestó el contratista sobre costos y gastos?",
                             [SIN_COSTOS, SIN_MANIFESTACION, CON_COSTOS], key="v383_manif",
                             help="La manifestación se hace bajo la gravedad de juramento, por ejemplo en la factura o cuenta de cobro.")

    if manifestacion == CON_COSTOS:
        # No usa la tabla del 383: van las tarifas de los arts. 392 y 401
        tipo_pago = st.radio("Tipo de pago", ["Honorarios", "Servicios generales"], horizontal=True, key="v383_tipo")
        if tipo_pago == "Honorarios":
            tarifa_383 = 10.0 if es_no_declarante else 11.0
            base_min_383 = 0
        else:
            tarifa_383 = 6.0 if es_no_declarante else 4.0
            base_min_383 = BASE_SERVICIOS_UVT * VALOR_UVT
        supera_383 = total_383 > 0 and total_383 >= base_min_383
        rete_383 = round(total_383 * tarifa_383 / 100) if supera_383 else 0
        st.warning("Como tomará costos y gastos, no se usa la tabla del artículo 383 sino la tarifa fija tradicional.")
        fila_383 = {
            "Concepto": f"👤 {tipo_pago} (tarifa fija)",
            "Monto Ingresado": pesos(total_383),
            "Base Mínima (UVT)": f"{pesos(base_min_383)} ({BASE_SERVICIOS_UVT} UVT)" if base_min_383 else "Sin mínimo",
            "¿Supera Base?": "SÍ" if supera_383 else "NO",
            "Tarifa": f"{tarifa_383}%" if supera_383 else "N/A",
            "Retención": pesos(rete_383),
        }
    else:
        aportes_auto = st.checkbox("Calcular automáticamente salud y pensión (sobre el 40 % del ingreso)",
                                   value=True, key="v383_auto",
                                   help="Desmárcala para escribir lo que muestra la planilla, o si es pensionado y no cotiza a pensión.")
        if aportes_auto:
            aportes = aportes_obligatorios(ingreso_mes, p["smmlv"])
        else:
            aportes = st.number_input("Salud + pensión + solidaridad pagados por mes ($)", min_value=0.0,
                                      step=10000.0, format="%.0f", key="v383_aportes",
                                      help="Solo la parte que corresponde a este contrato. No incluyas ARL.")

        with st.expander("Deducciones y aportes voluntarios (valores por mes, con soporte)"):
            tiene_dependientes = st.checkbox("Tiene dependientes certificados", key="v383_dep",
                                             help="10 % del ingreso bruto, máximo 32 UVT al mes.")
            vivienda = st.number_input("Intereses de crédito de vivienda ($)", min_value=0.0, step=10000.0,
                                       format="%.0f", key="v383_viv", help="Máximo 100 UVT al mes.")
            prepagada = st.number_input("Medicina prepagada o seguro de salud ($)", min_value=0.0, step=10000.0,
                                        format="%.0f", key="v383_med", help="Máximo 16 UVT al mes.")
            voluntarios = st.number_input("Pensión voluntaria y AFC ($)", min_value=0.0, step=10000.0,
                                          format="%.0f", key="v383_vol",
                                          help="Máximo 30 % del ingreso y 3.800 UVT al año.")

        usado_25 = usado_global = None
        with st.expander("Control de los topes anuales"):
            st.caption(f"Tope de la renta exenta del 25 %: {p['tope_exenta_25']:,} UVT al año. "
                       f"Tope de todos los beneficios: 40 % y {p['tope_global']:,} UVT al año.")
            control = st.radio("¿Cómo controlar los topes?",
                               ["Dividirlos en 12 meses", "Usar el acumulado del año"], key="v383_control")
            if control == "Usar el acumulado del año":
                usado_25 = st.number_input("Renta exenta del 25 % ya usada este año ($)", min_value=0.0,
                                           step=100000.0, format="%.0f", key="v383_u25")
                usado_global = st.number_input("Total de deducciones y rentas exentas ya usadas este año ($)", min_value=0.0,
                                               step=100000.0, format="%.0f", key="v383_uglob")

        if total_383 > 0:
            aplica_25 = manifestacion == SIN_COSTOS
            rete_383 = 0
            for _ in range(int(meses)):
                r = calcular_383(ingreso_mes, aportes, tiene_dependientes, vivienda, prepagada,
                                 voluntarios, aplica_25, p, usado_25, usado_global)
                rete_383 += r["retencion"]
                if usado_25 is not None:   # cada mes consume cupo del siguiente
                    usado_25 += r["exenta_25"]
                    usado_global += r["beneficios"]

            if not aplica_25:
                st.warning("Sin la manifestación escrita se aplica la tabla, pero no la renta exenta del 25 %.")

            umbral = p["tabla_383"][0][1]
            supera_383 = r["base_uvt"] > umbral

            titulo = "Ver depuración de la base" + (" (último mes)" if meses > 1 else "")
            with st.expander(titulo, expanded=True):
                st.table([
                    {"Paso": "Ingreso del mes", "Valor": pesos(ingreso_mes)},
                    {"Paso": "(−) Salud, pensión y solidaridad", "Valor": pesos(aportes)},
                    {"Paso": "(=) Ingreso neto", "Valor": pesos(r["neto"])},
                    {"Paso": "Dependientes", "Valor": pesos(r["dependientes"])},
                    {"Paso": "Intereses de vivienda", "Valor": pesos(r["vivienda"])},
                    {"Paso": "Medicina prepagada", "Valor": pesos(r["prepagada"])},
                    {"Paso": "Pensión voluntaria y AFC", "Valor": pesos(r["voluntarios"])},
                    {"Paso": "Renta exenta del 25 %", "Valor": pesos(r["exenta_25"])},
                    {"Paso": "Límite de beneficios (40 % o tope en UVT)", "Valor": pesos(r["limite"])},
                    {"Paso": "(−) Beneficios aceptados", "Valor": pesos(r["beneficios"])},
                    {"Paso": "(=) Base gravable", "Valor": f"{pesos(r['base'])} ({r['base_uvt']:,.2f} UVT)"},
                    {"Paso": "Tarifa marginal", "Valor": f"{r['tarifa'] * 100:.0f}%"},
                    {"Paso": "Retención del mes", "Valor": pesos(r["retencion"])},
                ])
                if r["solicitado"] > r["limite"]:
                    st.caption("Los beneficios superan el límite, por eso se recortaron.")

            fila_383 = {
                "Concepto": "👤 Artículo 383",
                "Monto Ingresado": pesos(total_383),
                "Base Mínima (UVT)": f"{pesos(umbral * VALOR_UVT)} ({umbral} UVT, ya depurada)",
                "¿Supera Base?": "SÍ" if supera_383 else "NO",
                "Tarifa": f"Tabla ({rete_383 / total_383 * 100:.2f}% efectiva)" if rete_383 > 0 else "N/A",
                "Retención": pesos(rete_383),
            }

    st.metric(label="Retención del contratista", value=pesos(rete_383))

st.markdown("---")

# ==========================================
# SECCIÓN 5: CONSOLIDADO Y DECISIÓN DE RETENCIÓN
# ==========================================
st.subheader("📊 Diagnóstico Consolidado")

if total_servicios == 0 and total_compras == 0 and total_383 == 0:
    st.info("Agrega conceptos en las secciones de arriba para ver el análisis de retención.")
else:
    # 1. Evaluación de Servicios
    base_min_servicios = BASE_SERVICIOS_UVT * VALOR_UVT
    aplica_rete_servicios = total_servicios >= base_min_servicios
    tarifa_s = 6.0 if es_no_declarante else 4.0
    rete_s = total_servicios * tarifa_s / 100 if aplica_rete_servicios else 0.0

    # 2. Evaluación de Compras
    base_min_compras = BASE_COMPRAS_UVT * VALOR_UVT
    aplica_rete_compras = total_compras >= base_min_compras
    tarifa_c = 3.5 if es_no_declarante else 2.5
    rete_c = total_compras * tarifa_c / 100 if aplica_rete_compras else 0.0

    # 3. Presentar Resultados en Tabla Limpia
    st.markdown("### Resumen por concepto")
    st.write(f"**Proveedor:** {perfil_proveedor}")

    tabla_datos = [
        {
            "Concepto": "🛠️ Servicios",
            "Monto Ingresado": pesos(total_servicios),
            "Base Mínima (UVT)": f"{pesos(base_min_servicios)} ({BASE_SERVICIOS_UVT} UVT)",
            "¿Supera Base?": "SÍ" if aplica_rete_servicios else "NO",
            "Tarifa": f"{tarifa_s}%" if aplica_rete_servicios else "N/A",
            "Retención": pesos(rete_s)
        },
        {
            "Concepto": "🛒 Compras",
            "Monto Ingresado": pesos(total_compras),
            "Base Mínima (UVT)": f"{pesos(base_min_compras)} ({BASE_COMPRAS_UVT} UVT)",
            "¿Supera Base?": "SÍ" if aplica_rete_compras else "NO",
            "Tarifa": f"{tarifa_c}%" if aplica_rete_compras else "N/A",
            "Retención": pesos(rete_c)
        }
    ]
    if total_383 > 0 and fila_383:
        tabla_datos.append(fila_383)
    st.table(tabla_datos)

    # Totales finales
    total_factura = float(total_servicios + total_compras + total_383)
    total_retenciones = float(rete_s + rete_c + rete_383)
    neto_a_pagar = max(total_factura - total_retenciones, 0.0)

    st.markdown("---")
    st.markdown("### Resumen de Pago")

    col_f1, col_f2, col_f3 = st.columns(3)

    val_retenciones = pesos(total_retenciones)
    col_f1.metric(label="Total Facturado (Bruto)", value=pesos(total_factura))

    # El delta solo se muestra si realmente hay retenciones que restar
    if total_retenciones > 0:
        col_f2.metric(
            label="Total Retenciones",
            value=val_retenciones,
            delta=f"-{val_retenciones}",
            delta_color="inverse"
        )
    else:
        col_f2.metric(label="Total Retenciones", value="$0")

    col_f3.metric(label="Neto a Pagar al Proveedor", value=pesos(neto_a_pagar))
