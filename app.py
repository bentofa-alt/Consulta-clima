import json
import requests
import pandas as pd
import streamlit as st

import folium
from folium.plugins import Draw
from streamlit_folium import st_folium

from shapely.geometry import shape
import matplotlib.pyplot as plt

# utils
from utils import obter_dados_climaticos, centroid_from_geojson_feature, pick_feature_from_geojson, latlon_from_shapely_point

if "clima_df" not in st.session_state:
    st.session_state.clima_df = None

if "monthly_climate" not in st.session_state:
    st.session_state.monthly_climate = None

# -----------------------------
# UI
# -----------------------------
st.set_page_config(page_title="Consulta-clima", layout="wide")
st.title("🌦️ Análise histórica de dados climáticos")



with st.sidebar:
    st.header("Configurações")

    # Datas no formato exigido pela NASA POWER: YYYYMMDD
    start = st.date_input("Data inicial")
    end = st.date_input("Data final")

    start_date = start.strftime("%Y%m%d")
    end_date = end.strftime("%Y%m%d")

    st.caption("A NASA POWER usa datas no formato YYYYMMDD.")

    st.divider()

    st.subheader("Entrada geoespacial")

    mode = st.radio(
        "Como você quer definir a localização?",
        ["Desenhar no mapa", "Upload GeoJSON"],
        index=0,
    )
   
    uploaded = None

    if mode == "Upload GeoJSON":
        uploaded = st.file_uploader("Envie um GeoJSON (Point/Polygon)", type=["geojson", "json"])
        

    st.divider()

    st.subheader("Variáveis")
    st.code("PRECTOTCORR (prec) e T2M (temp)")

# -----------------------------
# Mapa
# -----------------------------

selected_lat = None
selected_lon = None
selected_source = None
selected_feature_preview = None


st.subheader("🗺️ Mapa")

# mapa base
m = folium.Map(location=[-15.0, -55.0], zoom_start=4, control_scale=True)

# Ferramenta de desenho
draw = Draw(
    export=False,
    draw_options={
        "polyline": False,
        "circle": True,
        "circlemarker": False,
        "marker": True,
        "polygon": True,
        "rectangle": True,
    },
    edit_options={"edit": True, "remove": True},
)
draw.add_to(m)

# Se upload: desenha no mapa
if uploaded is not None:
    try:
        geojson_obj = json.loads(uploaded.read().decode("utf-8"))
        feature = pick_feature_from_geojson(geojson_obj)
        selected_feature_preview = feature

        # adiciona ao mapa
        folium.GeoJson(feature, name="uploaded_geojson").add_to(m)

        pt = centroid_from_geojson_feature(feature)

        lat, lon = latlon_from_shapely_point(pt)

        folium.Marker([lat, lon], tooltip="Centróide usado na consulta").add_to(m)

        selected_lat, selected_lon = lat, lon
        selected_source = "Upload GeoJSON (centróide)"
    except Exception as e:
        st.error(f"Erro ao ler GeoJSON: {e}")

# renderiza e captura desenho
map_data = st_folium(m, width=None, height=560)

if mode == "Desenhar no mapa":
    # streamlit-folium costuma devolver o último desenho em map_data["last_active_drawing"]
    lad = map_data.get("last_active_drawing")
    st.write(lad)

    if lad and isinstance(lad, dict) and "geometry" in lad:
        try:
            feature = {"type": "Feature", "properties": {}, "geometry": lad["geometry"]}

            selected_feature_preview = feature

            pt = centroid_from_geojson_feature(feature)
            lat, lon = latlon_from_shapely_point(pt)

            selected_lat, selected_lon = lat, lon
            selected_source = f"Desenho no mapa ({shape(lad['geometry']).geom_type} → centróide)"

        except Exception as e:
            st.error(f"Erro ao interpretar desenho: {e}")

# Mostra coordenadas
st.caption("Local selecionado para consulta (NASA POWER é por ponto):")
if selected_lat is not None and selected_lon is not None:
    st.success(f"Lat: {selected_lat:.4f} | Lon: {selected_lon:.4f}  •  Fonte: {selected_source}")
else:
    st.info("Desenhe um ponto/polígono no mapa ou faça upload de um GeoJSON.")

with st.expander("Ver GeoJSON usado (preview)"):
    if selected_feature_preview:
        st.json(selected_feature_preview)
    else:
        st.write("Nada selecionado ainda.")

# -----------------------------
# Consulta + outputs
# -----------------------------
st.subheader("📈 Dados e gráficos")

can_query = (selected_lat is not None) and (selected_lon is not None)

if not can_query:
    st.warning("Selecione uma localização para habilitar a consulta.")
else:
    if start > end:
        st.error("A data inicial precisa ser menor ou igual à data final.")
    else:
        if st.sidebar.button("Buscar dados NASA POWER", type="primary"):
            try:
                with st.spinner("Consultando NASA POWER..."):
                    df = obter_dados_climaticos(
                        long_x=selected_lon,
                        lat_y=selected_lat,
                        start_date=start_date,
                        end_date=end_date,
                    )
                # Controle da sessão
                st.session_state.clima_df = df
                st.session_state.monthly_climate = None  # invalida resumo mensal

                st.success(f"OK! {len(df)} registros diários retornados.")

                styled_df = (
                    df.style
                    # Azul para precipitação
                    .background_gradient(
                        subset=["prec"],
                        cmap="Blues"
                    )
                    # Vermelho para temperatura
                    .background_gradient(
                        subset=["temp"],
                        cmap="Reds"
                    )
                    # Formatação opcional
                    .format({
                        "prec": "{:.1f}",
                        "temp": "{:.1f}"
                    })
                )

                st.data_editor(
                    styled_df,
                    use_container_width=True,
                    disabled=True  # evita edição
                )

                # Gráfico precipitação
                st.markdown("**Precipitação (mm/dia) — PRECTOTCORR**")
                fig1 = plt.figure()
                plt.plot(df.index, df["prec"])
                plt.xlabel("Data")
                plt.ylabel("mm")
                st.pyplot(fig1)

                # Gráfico temperatura
                st.markdown("**Temperatura (°C) — T2M**")
                fig2 = plt.figure()
                plt.plot(df.index, df["temp"], color="orange")
                plt.xlabel("Data")
                plt.ylabel("°C")
                st.pyplot(fig2)


                # Download
                csv = df.to_csv(index=True).encode("utf-8")
                st.download_button(
                    "⬇️ Baixar CSV diário",
                    data=csv,
                    file_name="nasa_power_daily.csv",
                    mime="text/csv",
                )
            except requests.HTTPError as e:
                st.error(f"Erro HTTP na NASA POWER: {e}")
            except Exception as e:
                st.error(f"Erro ao buscar/processar dados: {e}")
                st.markdown("**Resumo mensal (soma prec / média temp)**")


# Título/explicação 
st.markdown("**Resumo mensal (soma prec / média temp)**")
# Aqui a gente sempre recupera o df a partir do session_state.
# Isso garante que "df" exista (mesmo que seja None).
df = st.session_state.clima_df
# Só faz sentido calcular/mostrar o resumo se df já foi carregado e não está vazio.
if df is not None and not df.empty:

    # Se o resumo mensal ainda não foi calculado nesta sessão, calcula agora.
    if st.session_state.monthly_climate is None:

        # (Opcional didático) Mensagem para mostrar quando está calculando de verdade.
        st.write("📊 Calculando resumo mensal...")

        # Cria uma coluna 'ym' com "YYYY-MM" a partir do índice datetime.
        # - df.index.to_period("M") transforma a data para período mensal
        # - astype(str) vira string "2025-12" etc.
        monthly = (
            df.assign(ym=df.index.to_period("M").astype(str))
              # Agrupa por mês/ano ("ym")
              .groupby("ym", as_index=False)
              # Agrega:
              # - soma de precipitação no mês (prec_sum)
              # - média de temperatura no mês (temp_mean)
              .agg(
                  prec_sum=("prec", "sum"),
                  temp_mean=("temp", "mean")
              )
        )

        # Salva o resultado mensal na sessão para reaproveitar nos próximos reruns.
        st.session_state.monthly_climate = monthly

    else:
        # Se já existe, não recalcula: só reutiliza.
        st.write("⚡ Reutilizando resumo mensal da sessão")
        monthly = st.session_state.monthly_climate

    # Mostra o dataframe mensal (sempre aparece, mesmo após zoom/pan)
    st.dataframe(monthly, use_container_width=True)

else:
    # Caso df ainda não tenha sido carregado (ou está vazio), orienta o usuário.
    st.info("Clique em **Buscar dados NASA POWER** para carregar os dados e ver o resumo mensal.")

