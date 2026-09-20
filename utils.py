import json
import requests
import pandas as pd
import streamlit as st

import folium
from folium.plugins import Draw
from streamlit_folium import st_folium

from shapely.geometry import shape, Point
import matplotlib.pyplot as plt

# -----------------------------
# NASA POWER: função base
# -----------------------------
def obter_dados_climaticos(long_x, lat_y, start_date, end_date):
    """
    Obtém dados climáticos diários (precipitação e temperatura) na NASA POWER
    para um ponto (lon/lat).
    """
    variavel = "PRECTOTCORR,T2M"
    endpoint = (
        "https://power.larc.nasa.gov/api/temporal/daily/point"
        f"?parameters={variavel}"
        "&community=SB"
        f"&longitude={long_x}"
        f"&latitude={lat_y}"
        f"&start={start_date}"
        f"&end={end_date}"
        "&format=JSON"
    )

    r = requests.get(endpoint, timeout=60)
    r.raise_for_status()
    js = r.json()

    # Em geral vem como: properties -> parameter -> {VAR: {YYYYMMDD: value}}
    param = js["properties"]["parameter"]
    df = pd.DataFrame(param)

    # renomear colunas
    df.rename(columns={"PRECTOTCORR": "prec", "T2M": "temp"}, inplace=True)

    # índice YYYYMMDD -> datetime
    df.index = pd.to_datetime(df.index, format="%Y%m%d", errors="coerce")
    df = df.sort_index()

    # extrair mês/ano
    df["month"] = df.index.month
    df["year"] = df.index.year

    return df


# -----------------------------
# Helpers: extrair geometria
# -----------------------------
def centroid_from_geojson_feature(feature: dict) -> Point:
    """
    Recebe um 'Feature' GeoJSON e retorna shapely Point do centróide.
    - Se for Point -> ele mesmo.
    - Se for Polygon/MultiPolygon/Line/Rect -> centróide.
    """
    geom = feature.get("geometry")
    if not geom:
        raise ValueError("Feature sem geometry.")

    g = shape(geom)

    if g.geom_type == "Point":
        return g
    # Para qualquer outro tipo: usa centróide
    return g.centroid


def pick_feature_from_geojson(geojson_obj: dict) -> dict:
    """
    Retorna a primeira Feature encontrável.
    Aceita:
      - FeatureCollection
      - Feature
      - Geometry (embrulha em Feature)
    """
    if not isinstance(geojson_obj, dict):
        raise ValueError("GeoJSON inválido.")

    t = geojson_obj.get("type")

    if t == "FeatureCollection":
        feats = geojson_obj.get("features", [])
        if not feats:
            raise ValueError("FeatureCollection sem features.")
        return feats[0]

    if t == "Feature":
        return geojson_obj

    # se for Geometry pura: embrulha
    if "coordinates" in geojson_obj and "type" in geojson_obj:
        return {"type": "Feature", "properties": {}, "geometry": geojson_obj}

    raise ValueError("Formato GeoJSON não suportado.")


def latlon_from_shapely_point(pt: Point):
    # shapely: (x,y) = (lon,lat)
    return float(pt.y), float(pt.x)


