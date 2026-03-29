import streamlit as st
import pandas as pd
import geopandas as gpd
from shapely.geometry import Polygon, mapping
import math
import folium
from streamlit_folium import st_folium
from pyproj import Transformer
import json

# --- KONFIGURASI HALAMAN ---
st.set_page_config(page_title="MyLot Surveyor Pro", layout="wide", page_icon="🗺️")

# --- SISTEM LOGIN ---
def login():
    users_db = {"1": "ASZRUL", "2": "HAZRUL", "3": "FARZAT"}
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("## 🔐 MyLot MyHeaven")
        username = st.text_input("ID Pengguna ")
        password = st.text_input("Kata Laluan", type="password")
        submit = st.button("Log Masuk", use_container_width=True)
        if submit:
            if username in users_db and password == "admin123":
                st.session_state["logged_in"] = True
                st.session_state["current_user"] = users_db[username]
                st.rerun()
            else:
                st.error("ID atau Kata Laluan Salah.")

def dd_to_dms(dd):
    dd = float(dd) % 360
    degrees = int(dd)
    minutes_full = (dd - degrees) * 60
    minutes = int(minutes_full)
    seconds = int((minutes_full - minutes) * 60)
    return f"{degrees}° {minutes:02d}' {seconds:02d}\""

# --- APLIKASI UTAMA ---
def main_app():
    user_name = st.session_state.get("current_user", "Pengguna")
    st.sidebar.markdown(f"👤 **Pengguna: {user_name}**")
    
    if st.sidebar.button("🚪 Log Keluar"):
        st.session_state["logged_in"] = False
        st.rerun()

    st.title("🗺️ MYLOT SURVEYOR")

    # --- SIDEBAR SETTINGS ---
    st.sidebar.markdown("### ⚙️ Tetapan Peta")
    show_satelite = st.sidebar.toggle("🌍 Layer Satelit", value=True)
    epsg_code = st.sidebar.text_input("Kod EPSG:", value="4390")
    margin_val = st.sidebar.slider("🔍 Zum Keluar (Meter)", 0, 100, 5)

    st.sidebar.divider()
    st.sidebar.markdown("### 🏷️ Tetapan Label")
    show_stn = st.sidebar.checkbox("Papar Label STN", value=True)
    show_labels = st.sidebar.checkbox("Papar Bering & Jarak", value=True)
    show_area_label = st.sidebar.checkbox("Papar Label Luas", value=False)
    
    uploaded_file = st.file_uploader("Muat naik CSV (STN, E, N)", type=['csv'])

    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        df.columns = df.columns.str.strip() 
        
        if all(col in df.columns for col in ['STN', 'E', 'N']):
            df['E'] = pd.to_numeric(df['E'], errors='coerce')
            df['N'] = pd.to_numeric(df['N'], errors='coerce')
            df = df.dropna(subset=['E', 'N'])

            try:
                transformer = Transformer.from_crs(f"EPSG:{epsg_code}", "EPSG:4326", always_xy=True)
                df['lon'], df['lat'] = transformer.transform(df['E'].values, df['N'].values)
            except Exception as e:
                st.error(f"Ralat EPSG: {e}"); return

            # --- PROSES DATA UNTUK JADUAL & GEOJSON ---
            table_data = []
            poly_coords = []
            for i in range(len(df)):
                p1 = df.iloc[i]
                p2 = df.iloc[(i + 1) % len(df)]
                
                de, dn = p2['E'] - p1['E'], p2['N'] - p1['N']
                dist = math.sqrt(de**2 + dn**2)
                brg = math.degrees(math.atan2(de, dn)) % 360
                
                table_data.append({
                    "STN": int(p1['STN']),
                    "East (E)": f"{p1['E']:.3f}",
                    "North (N)": f"{p1['N']:.3f}",
                    "Bering": dd_to_dms(brg),
                    "Jarak (m)": f"{dist:.3f}"
                })
                poly_coords.append((p1['lon'], p1['lat']))

            # 1. Bina Poligon
            poly_shape = Polygon(poly_coords)
            cx, cy = poly_shape.centroid.y, poly_shape.centroid.x
            
            # 2. Plotting Folium
            tiles = 'https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}' if show_satelite else 'openstreetmap'
            m = folium.Map(location=[cx, cy], zoom_start=19, tiles=tiles, attr='Google')
            
            # Margin Logic
            lat_m = margin_val * 0.000009
            lon_m = lat_m / math.cos(math.radians(cx))
            m.fit_bounds([[df['lat'].min()-lat_m, df['lon'].min()-lon_m], [df['lat'].max()+lat_m, df['lon'].max()+lon_m]])

            # Layers
            fg_poly = folium.FeatureGroup(name="Lot").add_to(m)
            fg_label = folium.FeatureGroup(name="Labels").add_to(m)

            folium.Polygon(
                locations=[[r.lat, r.lon] for r in df.itertuples()],
                color="#FFFF00", weight=4, fill=True, fill_opacity=0.2
            ).add_to(fg_poly)

            # Labeling
            for i in range(len(df)):
                row = df.iloc[i]
                if show_stn:
                    folium.Marker(
                        [row.lat, row.lon],
                        icon=folium.DivIcon(html=f'<div style="color:white; background:red; border-radius:50%; width:20px; height:20px; text-align:center; font-size:8pt; font-weight:bold; border:1px solid white;">{int(row.STN)}</div>')
                    ).add_to(fg_label)
                
                if show_labels:
                    p2 = df.iloc[(i + 1) % len(df)]
                    mid = [(row.lat + p2.lat)/2, (row.lon + p2.lon)/2]
                    # Re-calculate for labels
                    de, dn = p2['E'] - row['E'], p2['N'] - row['N']
                    label_text = f"{dd_to_dms(math.degrees(math.atan2(de, dn)) % 360)}<br>{math.sqrt(de**2+dn**2):.3f}m"
                    folium.Marker(mid, icon=folium.DivIcon(html=f'<div style="font-size:8pt; color:#FFFF00; text-shadow:1px 1px #000; font-weight:bold; text-align:center; width:100px; margin-left:-50px;">{label_text}</div>')).add_to(fg_label)

            if show_area_label:
                folium.Marker([cx, cy], icon=folium.DivIcon(html=f'<div style="color:#00FF00; font-weight:bold; text-shadow:2px 2px #000; width:150px; text-align:center; margin-left:-75px;">LUAS: {poly_shape.area:.2f} m²</div>')).add_to(fg_poly)

            # TAMPILAN
            st_folium(m, width=1200, height=550, returned_objects=[])

            # --- BAHAGIAN BARU: EXPORT & TABLE ---
            st.divider()
            c1, c2 = st.columns([8, 2])
            with c1:
                st.subheader("📊 Attribute Table")
            with c2:
                # Prepare GeoJSON
                gdf = gpd.GeoDataFrame([{'geometry': poly_shape, 'luas_m2': poly_shape.area, 'user': user_name}], crs="EPSG:4326")
                geojson_str = gdf.to_json()
                st.download_button(
                    label="💾 Export GeoJSON",
                    data=geojson_str,
                    file_name=f"lot_{user_name}.geojson",
                    mime="application/json",
                    use_container_width=True
                )

            st.dataframe(pd.DataFrame(table_data), use_container_width=True, hide_index=True)
            
            st.sidebar.divider()
            st.sidebar.metric("Luas (m²)", f"{poly_shape.area:.2f}")
            st.sidebar.write(f"Sistem: EPSG:{epsg_code}")
        else:
            st.error("Format CSV salah (Perlu STN, E, N)")
    else:
        st.info("Sila muat naik fail CSV.")

# RUN
if "logged_in" not in st.session_state: st.session_state["logged_in"] = False
if not st.session_state["logged_in"]: login()
else: main_app()