import streamlit as st
import requests
import time
from datetime import datetime, timezone
import math
import json

# 페이지 설정
st.set_page_config(
    page_title="🚀 Sky Tracker",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS 스타일링
st.markdown("""
<style>
.main-header {
    background: linear-gradient(90deg, #1e3c72, #2a5298);
    padding: 2rem;
    border-radius: 10px;
    color: white;
    text-align: center;
    margin-bottom: 2rem;
}
.metric-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    padding: 1rem;
    border-radius: 10px;
    color: white;
    text-align: center;
    margin: 0.5rem 0;
}
.iss-card {
    background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
    padding: 1.5rem;
    border-radius: 10px;
    color: white;
    margin: 1rem 0;
}
.aircraft-card {
    background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
    padding: 1.5rem;
    border-radius: 10px;
    color: white;
    margin: 1rem 0;
}
.info-box {
    background: rgba(255,255,255,0.1);
    padding: 1rem;
    border-radius: 8px;
    border-left: 4px solid #00ff88;
    margin: 1rem 0;
}
.aircraft-item {
    background: rgba(255,255,255,0.05);
    padding: 0.8rem;
    margin: 0.5rem 0;
    border-radius: 5px;
    border-left: 3px solid #4facfe;
}
.error-box {
    background: rgba(255,0,0,0.1);
    padding: 1rem;
    border-radius: 8px;
    border-left: 4px solid #ff0000;
    color: #ff6b6b;
    margin: 1rem 0;
}
.success-box {
    background: rgba(0,255,0,0.1);
    padding: 1rem;
    border-radius: 8px;
    border-left: 4px solid #00ff00;
    color: #4caf50;
    margin: 1rem 0;
}
</style>
""", unsafe_allow_html=True)

# 사이드바 설정
st.sidebar.title("🌍 Sky Tracker")
st.sidebar.markdown("---")

# 설정
opensky_username = st.sidebar.text_input("OpenSky Username (선택사항)")
opensky_password = st.sidebar.text_input("OpenSky Password (선택사항)", type="password")
max_aircraft = st.sidebar.slider("최대 항공기 수", 20, 200, 50)  # 기본값을 50으로 줄임
update_interval = st.sidebar.slider("업데이트 간격(초)", 15, 60, 30)
auto_refresh = st.sidebar.checkbox("자동 새로고침")

# 디버그 모드
debug_mode = st.sidebar.checkbox("디버그 모드")

# ISS 데이터 가져오기
@st.cache_data(ttl=30)  # TTL을 30초로 늘림
def get_iss_location():
    try:
        if debug_mode:
            st.sidebar.write("🔍 ISS 데이터 요청 중...")
        
        response = requests.get("http://api.open-notify.org/iss-now.json", timeout=15)
        
        if debug_mode:
            st.sidebar.write(f"ISS API 응답: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            if debug_mode:
                st.sidebar.write(f"ISS 데이터: {data}")
            
            return {
                'latitude': float(data['iss_position']['latitude']),
                'longitude': float(data['iss_position']['longitude']),
                'timestamp': data['timestamp']
            }
        else:
            st.error(f"ISS API 오류: HTTP {response.status_code}")
            return None
    except requests.exceptions.Timeout:
        st.error("⏰ ISS API 요청 시간 초과")
        return None
    except requests.exceptions.ConnectionError:
        st.error("🌐 ISS API 연결 오류")
        return None
    except Exception as e:
        st.error(f"ISS 데이터 오류: {str(e)}")
        return None

# ISS 승무원 정보
@st.cache_data(ttl=600)  # 10분 캐시
def get_iss_crew():
    try:
        if debug_mode:
            st.sidebar.write("🔍 ISS 승무원 데이터 요청 중...")
        
        response = requests.get("http://api.open-notify.org/astros.json", timeout=15)
        
        if debug_mode:
            st.sidebar.write(f"승무원 API 응답: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            crew_in_iss = [person for person in data['people'] if person['craft'] == 'ISS']
            
            if debug_mode:
                st.sidebar.write(f"ISS 승무원 수: {len(crew_in_iss)}")
            
            return crew_in_iss
        else:
            st.error(f"승무원 API 오류: HTTP {response.status_code}")
            return []
    except Exception as e:
        st.error(f"ISS 승무원 데이터 오류: {str(e)}")
        return []

# 항공기 데이터 가져오기 (개선된 버전)
@st.cache_data(ttl=30)
def get_aircraft_data(username=None, password=None, max_count=50):
    try:
        if debug_mode:
            st.sidebar.write("🔍 항공기 데이터 요청 중...")
        
        url = "https://opensky-network.org/api/states/all"
        auth = None
        if username and password:
            auth = (username, password)
            if debug_mode:
                st.sidebar.write("🔐 인증 정보 사용")
        
        # 타임아웃을 늘리고 재시도 로직 추가
        for attempt in range(3):
            try:
                response = requests.get(url, auth=auth, timeout=30)
                
                if debug_mode:
                    st.sidebar.write(f"항공기 API 응답 (시도 {attempt+1}): {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    
                    if not data or not data.get('states'):
                        if debug_mode:
                            st.sidebar.write("⚠️ 빈 응답 데이터")
                        return []
                    
                    aircraft_list = []
                    processed = 0
                    
                    for state in data['states']:
                        if processed >= max_count:
                            break
                        
                        # 필수 데이터 체크 (위도, 경도)
                        if state[6] is not None and state[5] is not None:
                            try:
                                aircraft_info = {
                                    'icao24': state[0] or 'Unknown',
                                    'callsign': state[1].strip() if state[1] else 'N/A',
                                    'origin_country': state[2] or 'Unknown',
                                    'longitude': float(state[5]),
                                    'latitude': float(state[6]),
                                    'altitude': int(state[7]) if state[7] is not None else 0,
                                    'velocity': float(state[9]) if state[9] is not None else 0,
                                    'heading': float(state[10]) if state[10] is not None else 0
                                }
                                aircraft_list.append(aircraft_info)
                                processed += 1
                            except (ValueError, TypeError) as e:
                                if debug_mode:
                                    st.sidebar.write(f"항공기 데이터 파싱 오류: {e}")
                                continue
                    
                    if debug_mode:
                        st.sidebar.write(f"✅ 성공적으로 처리된 항공기: {len(aircraft_list)}대")
                    
                    return aircraft_list
                
                elif response.status_code == 429:
                    st.warning(f"⏱️ API 제한 (시도 {attempt+1}/3). {5*(attempt+1)}초 후 재시도...")
                    time.sleep(5 * (attempt + 1))
                    continue
                
                else:
                    st.error(f"OpenSky API 오류: HTTP {response.status_code}")
                    return []
                    
            except requests.exceptions.Timeout:
                if attempt < 2:
                    st.warning(f"⏰ 요청 시간 초과 (시도 {attempt+1}/3). 재시도 중...")
                    time.sleep(2)
                    continue
                else:
                    st.error("⏰ OpenSky API 연결 시간 초과 (모든 재시도 실패)")
                    return []
            
            except requests.exceptions.ConnectionError:
                st.error("🌐 OpenSky API 연결 오류")
                return []
        
        return []
        
    except Exception as e:
        st.error(f"항공기 데이터 처리 오류: {str(e)}")
        if debug_mode:
            st.sidebar.write(f"상세 오류: {e}")
        return []

# 거리 계산
def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat/2) * math.sin(dlat/2) + 
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * 
         math.sin(dlon/2) * math.sin(dlon/2))
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

# 메인 헤더
st.markdown("""
<div class="main-header">
    <h1>🚀 Sky Tracker</h1>
    <h3>실시간 ISS & 항공기 추적 시스템</h3>
    <p>OpenSky Network와 Open Notify API를 활용한 실시간 추적</p>
</div>
""", unsafe_allow_html=True)

# 새로고침 버튼
col1, col2, col3 = st.columns([1, 1, 1])
with col2:
    if st.button("🔄 데이터 새로고침", type="primary", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

# 데이터 로딩 상태 표시
status_container = st.container()

with status_container:
    with st.spinner("🌍 실시간 데이터 로딩 중..."):
        # ISS 데이터 로딩
        iss_data = get_iss_location()
        
        # ISS 승무원 데이터 로딩
        iss_crew = get_iss_crew()
        
        # 항공기 데이터 로딩
        aircraft_data = get_aircraft_data(opensky_username, opensky_password, max_aircraft)

# 데이터 로딩 결과 표시
if debug_mode:
    st.markdown("### 🔍 디버그 정보")
    col1, col2 = st.columns(2)
    
    with col1:
        if iss_data:
            st.markdown("""
            <div class="success-box">
                ✅ ISS 데이터 로딩 성공
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown("""
            <div class="error-box">
                ❌ ISS 데이터 로딩 실패
            </div>
            """, unsafe_allow_html=True)
    
    with col2:
        if aircraft_data:
            st.markdown(f"""
            <div class="success-box">
                ✅ 항공기 데이터 로딩 성공 ({len(aircraft_data)}대)
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown("""
            <div class="error-box">
                ❌ 항공기 데이터 로딩 실패
            </div>
            """, unsafe_allow_html=True)

# 메트릭 표시
col1, col2, col3, col4 = st.columns(4)

with col1:
    if iss_data:
        st.metric("🚀 ISS 상태", "온라인", "✅")
    else:
        st.metric("🚀 ISS 상태", "오프라인", "❌")

with col2:
    crew_count = len(iss_crew) if iss_crew else 0
    st.metric("👨‍🚀 ISS 승무원", f"{crew_count}명")

with col3:
    aircraft_count = len(aircraft_data) if aircraft_data else 0
    st.metric("✈️ 추적 항공기", f"{aircraft_count}대")

with col4:
    current_time = datetime.now(timezone.utc)
    st.metric("🕐 현재 시간 (UTC)", current_time.strftime("%H:%M:%S"))

# 개선된 지도 생성 함수
def create_interactive_map(iss_data, aircraft_data):
    # 데이터 안전성 체크
    iss_json = "null"
    aircraft_json = "[]"
    
    if iss_data:
        try:
            iss_json = json.dumps(iss_data)
        except Exception as e:
            st.error(f"ISS 데이터 JSON 변환 오류: {e}")
            iss_json = "null"
    
    if aircraft_data:
        try:
            # 유효한 항공기 데이터만 필터링
            valid_aircraft = []
            for aircraft in aircraft_data:
                if (-90 <= aircraft['latitude'] <= 90 and 
                    -180 <= aircraft['longitude'] <= 180):
                    valid_aircraft.append(aircraft)
            
            aircraft_json = json.dumps(valid_aircraft[:50])  # 최대 50대로 제한
            
            if debug_mode:
                st.sidebar.write(f"유효한 항공기: {len(valid_aircraft)}대")
                
        except Exception as e:
            st.error(f"항공기 데이터 JSON 변환 오류: {e}")
            aircraft_json = "[]"
    
    map_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css">
        <script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js"></script>
    </head>
    <body>
        <div id="map" style="height: 500px; width: 100%; border-radius: 10px;"></div>
        
        <script>
            try {{
                // 데이터 파싱
                const issData = {iss_json};
                const aircraftData = {aircraft_json};
                
                console.log('ISS Data:', issData);
                console.log('Aircraft Data:', aircraftData);
                
                // 지도 초기화
                const map = L.map('map', {{
                    center: [20, 0],
                    zoom: 3,
                    zoomControl: true
                }});
                
                // 기본 타일 레이어 (OpenStreetMap)
                L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
                    maxZoom: 18,
                    attribution: '© OpenStreetMap contributors'
                }}).addTo(map);
                
                // 어두운 테마 타일 레이어 (대체)
                const darkLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                    maxZoom: 16,
                    attribution: '© Esri'
                }});
                
                // ISS 마커 추가
                if (issData && issData.latitude && issData.longitude) {{
                    const issIcon = L.divIcon({{
                        html: '<div style="font-size: 30px; text-shadow: 2px 2px 4px rgba(0,0,0,0.5);">🚀</div>',
                        iconSize: [40, 40],
                        iconAnchor: [20, 20],
                        className: 'iss-marker'
                    }});
                    
                    const issMarker = L.marker([issData.latitude, issData.longitude], {{ 
                        icon: issIcon 
                    }}).addTo(map);
                    
                    issMarker.bindPopup(`
                        <div style="font-family: Arial; min-width: 250px;">
                            <h3 style="color: #ff1744; margin-bottom: 10px;">🚀 국제우주정거장 (ISS)</h3>
                            <table style="width: 100%; font-size: 12px;">
                                <tr><td><b>위도:</b></td><td>${{issData.latitude.toFixed(6)}}°</td></tr>
                                <tr><td><b>경도:</b></td><td>${{issData.longitude.toFixed(6)}}°</td></tr>
                                <tr><td><b>고도:</b></td><td>~420km</td></tr>
                                <tr><td><b>속도:</b></td><td>~27,600 km/h</td></tr>
                                <tr><td><b>공전주기:</b></td><td>~90분</td></tr>
                            </table>
                        </div>
                    `);
                    
                    // ISS 가시 영역 (지평선까지의 거리)
                    L.circle([issData.latitude, issData.longitude], {{
                        color: '#ff1744',
                        fillColor: '#ff1744',
                        fillOpacity: 0.1,
                        radius: 2000000,
                        weight: 2
                    }}).addTo(map);
                    
                    // ISS 위치로 지도 중심 설정
                    map.setView([issData.latitude, issData.longitude], 4);
                    
                    console.log('ISS 마커 추가 완료');
                }} else {{
                    console.log('ISS 데이터 없음');
                }}
                
                // 항공기 마커 추가
                let aircraftCount = 0;
                if (aircraftData && Array.isArray(aircraftData)) {{
                    aircraftData.forEach((aircraft, index) => {{
                        try {{
                            if (aircraft.latitude && aircraft.longitude) {{
                                let color = '#0066ff'; // 기본 파란색
                                if (aircraft.altitude < 5000) {{
                                    color = '#ff9900'; // 주황색 (저고도)
                                }} else if (aircraft.altitude < 10000) {{
                                    color = '#00cc00'; // 초록색 (중고도)
                                }}
                                
                                const aircraftIcon = L.divIcon({{
                                    html: `<div style="color: ${{color}}; font-size: 18px; text-shadow: 1px 1px 2px rgba(0,0,0,0.7);">✈️</div>`,
                                    iconSize: [25, 25],
                                    iconAnchor: [12, 12],
                                    className: 'aircraft-marker'
                                }});
                                
                                const speed = aircraft.velocity * 3.6; // m/s to km/h
                                
                                const aircraftMarker = L.marker([aircraft.latitude, aircraft.longitude], {{ 
                                    icon: aircraftIcon 
                                }}).addTo(map);
                                
                                aircraftMarker.bindPopup(`
                                    <div style="font-family: Arial; min-width: 200px;">
                                        <h4 style="color: #1976d2; margin-bottom: 8px;">✈️ ${{aircraft.callsign}}</h4>
                                        <table style="width: 100%; font-size: 11px;">
                                            <tr><td><b>ICAO24:</b></td><td>${{aircraft.icao24}}</td></tr>
                                            <tr><td><b>국가:</b></td><td>${{aircraft.origin_country}}</td></tr>
                                            <tr><td><b>고도:</b></td><td>${{aircraft.altitude.toLocaleString()}}m</td></tr>
                                            <tr><td><b>속도:</b></td><td>${{speed.toFixed(0)}} km/h</td></tr>
                                            <tr><td><b>방향:</b></td><td>${{aircraft.heading.toFixed(0)}}°</td></tr>
                                        </table>
                                    </div>
                                `);
                                
                                aircraftCount++;
                            }}
                        }} catch (e) {{
                            console.error('항공기 마커 추가 오류:', e);
                        }}
                    }});
                    
                    console.log(`항공기 마커 추가 완료: ${{aircraftCount}}대`);
                }}
                
                // 범례 추가
                const legend = L.control({{position: 'bottomright'}});
                legend.onAdd = function (map) {{
                    const div = L.DomUtil.create('div', 'legend');
                    div.style.cssText = `
                        background: rgba(0,0,0,0.8);
                        color: white;
                        padding: 12px;
                        border-radius: 8px;
                        font-size: 12px;
                        line-height: 1.4;
                    `;
                    div.innerHTML = `
                        <h4 style="margin: 0 0 8px 0; color: #fff;">📍 범례</h4>
                        🚀 <span style="color: #ff1744;">빨간색</span>: ISS<br>
                        ✈️ <span style="color: #0066ff;">파란색</span>: 고고도 (10km+)<br>
                        ✈️ <span style="color: #00cc00;">초록색</span>: 중고도 (5-10km)<br>
                        ✈️ <span style="color: #ff9900;">주황색</span>: 저고도 (5km↓)
                    `;
                    return div;
                }};
                legend.addTo(map);
                
                // 레이어 컨트롤 추가
                const baseLayers = {{
                    "기본": L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png'),
                    "어두운 테마": darkLayer
                }};
                
                L.control.layers(baseLayers).addTo(map);
                
                console.log('지도 초기화 완료');
                
            }} catch (error) {{
                console.error('지도 생성 오류:', error);
                document.getElementById('map').innerHTML = `
                    <div style="display: flex; align-items: center; justify-content: center; height: 100%; background: #f5f5f5; color: #666;">
                        <div style="text-align: center;">
                            <h3>⚠️ 지도 로딩 오류</h3>
                            <p>지도를 표시할 수 없습니다. 네트워크 연결을 확인해주세요.</p>
                            <p style="font-size: 12px;">오류: ${{error.message}}</p>
                        </div>
                    </div>
                `;
            }}
        </script>
    </body>
    </html>
    """
    return map_html

# 지도 표시
st.subheader("🗺️ 실시간 추적 지도")

try:
    map_html = create_interactive_map(iss_data, aircraft_data)
    st.components.v1.html(map_html, height=520)
except Exception as e:
    st.error(f"지도 생성 오류: {e}")
    
    # 대체 지도 (간단한 텍스트 기반)
    if iss_data or aircraft_data:
        st.info("📍 **대체 표시**: 지도 대신 좌표 정보를 표시합니다.")
        
        if iss_data:
            st.markdown(f"""
            **🚀 ISS 위치**: {iss_data['latitude']:.4f}°, {iss_data['longitude']:.4f}°
            """)
        
        if aircraft_data:
            st.markdown(f"**✈️ 항공기**: {len(aircraft_data)}대 추적 중")

# ISS 상세 정보
if iss_data:
    st.markdown("""
    <div class="iss-card">
        <h2>🚀 국제우주정거장 (ISS) 상세 정보</h2>
    </div>
    """, unsafe_allow_html=True)
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown(f"""
        <div class="info-box">
            <h4>📍 현재 위치</h4>
            <b>위도:</b> {iss_data['latitude']:.6f}°<br>
            <b>경도:</b> {iss_data['longitude']:.6f}°<br>
            <b>고도:</b> ~420km<br>
            <b>속도:</b> ~27,600 km/h<br>
            <b>공전주기:</b> ~90분 (하루 16바퀴)
        </div>
        """, unsafe_allow_html=True)
        
        # Google 지도 링크
        google_link = f"https://www.google.com/maps?q={iss_data['latitude']},{iss_data['longitude']}&z=8"
        st.markdown(f"🔗 [Google 지도에서 ISS 위치 보기]({google_link})")
    
    with col2:
        if iss_crew:
            crew_html = "<br>".join([f"{i+1}. <b>{crew['name']}</b>" for i, crew in enumerate(iss_crew)])
            st.markdown(f"""
            <div class="info-box">
                <h4>👨‍🚀 현재 ISS 승무원 ({len(iss_crew)}명)</h4>
                {crew_html}
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown("""
            <div class="info-box">
                <h4>👨‍🚀 ISS 승무원</h4>
                ⚠️ 승무원 정보를 불러올 수 없습니다.
            </div>
            """, unsafe_allow_html=True)
else:
    st.error("🚀 ISS 위치 데이터를 가져올 수 없습니다. 인터넷 연결을 확인해주세요.")

# 항공기 통계 및 분석
if aircraft_data:
    st.markdown("""
    <div class="aircraft-card">
        <h2>✈️ 항공기 실시간 분석</h2>
    </div>
    """, unsafe_allow_html=True)
    
    # 통계 계산
    country_stats = {}
    altitude_stats = {'0-5km': 0, '5-10km': 0, '10km+': 0}
    speeds = []
    
    for aircraft in aircraft_data:
        # 국가별
        country = aircraft['origin_country']
        country_stats[country] = country_stats.get(country, 0) + 1
        
        # 고도별
        alt = aircraft['altitude']
        if alt < 5000:
            altitude_stats['0-5km'] += 1
        elif alt < 10000:
            altitude_stats['5-10km'] += 1
        else:
            altitude_stats['10km+'] += 1
        
        # 속도
        if aircraft['velocity'] > 0:
            speeds.append(aircraft['velocity'] * 3.6)
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.markdown("**🌍 국가별 항공기 (Top 8)**")
        sorted_countries = sorted(country_stats.items(), key=lambda x: x[1], reverse=True)[:8]
        for country, count in sorted_countries:
            st.markdown(f"• **{country}**: {count}대")
    
    with col2:
        st.markdown("**📊 고도별 분포**")
        total = len(aircraft_data)
        for alt_range, count in altitude_stats.items():
            percentage = (count / total * 100) if total else 0
            st.markdown(f"• **{alt_range}**: {count}대 ({percentage:.1f}%)")
    
    with col3:
        if speeds:
            avg_speed = sum(speeds) / len(speeds)
            max_speed = max(speeds)
            min_speed = min(speeds)
            st.markdown("**⚡ 속도 통계**")
            st.markdown(f"• **평균**: {avg_speed:.0f} km/h")
            st.markdown(f"• **최고**: {max_speed:.0f} km/h")
            st.markdown(f"• **최저**: {min_speed:.0f} km/h")

else:
    st.warning("⚠️ 항공기 데이터를 불러올 수 없습니다. OpenSky Network 서버가 혼잡하거나 연결에 문제가 있을 수 있습니다.")
    
    # 연결 문제 해결 팁
    st.markdown("""
    <div class="info-box">
        <h4>🔧 문제 해결 팁</h4>
        1. <b>계정 등록</b>: OpenSky Network에 무료 계정을 만들면 더 안정적입니다<br>
        2. <b>시간 조정</b>: 업데이트 간격을 늘려보세요 (30-60초)<br>
        3. <b>항공기 수 줄이기</b>: 최대 항공기 수를 20-50대로 설정<br>
        4. <b>네트워크 확인</b>: 인터넷 연결이 안정적인지 확인하세요
    </div>
    """, unsafe_allow_html=True)

# 항공기 상세 테이블
if aircraft_data:
    with st.expander("📋 항공기 상세 리스트 보기", expanded=False):
        # 고도순 정렬
        sorted_aircraft = sorted(aircraft_data, key=lambda x: x['altitude'], reverse=True)
        
        st.markdown("**실시간 항공기 정보 (고도순, 상위 20개)**")
        
        for i, aircraft in enumerate(sorted_aircraft[:20], 1):
            speed_kmh = aircraft['velocity'] * 3.6 if aircraft['velocity'] else 0
            
            # 방향 화살표
            heading = aircraft['heading']
            if 315 <= heading or heading < 45:
                direction = "→ 동쪽"
            elif 45 <= heading < 135:
                direction = "↓ 남쪽"  
            elif 135 <= heading < 225:
                direction = "← 서쪽"
            else:
                direction = "↑ 북쪽"
            
            st.markdown(f"""
            <div class="aircraft-item">
                <b>{i}. {aircraft['callsign']}</b> ({aircraft['origin_country']})<br>
                📍 {aircraft['latitude']:.3f}°, {aircraft['longitude']:.3f}° | 
                📏 {aircraft['altitude']:,}m | 
                ⚡ {speed_kmh:.0f} km/h | 
                🧭 {direction} ({heading:.0f}°)
            </div>
            """, unsafe_allow_html=True)

# 사이드바 정보
st.sidebar.markdown("---")
st.sidebar.info(f"""
💡 **실시간 현황**
- ISS 승무원: {len(iss_crew) if iss_crew else 0}명
- 추적 항공기: {len(aircraft_data) if aircraft_data else 0}대
- 업데이트 주기: {update_interval}초

🎯 **사용법**
- 지도 마커 클릭으로 상세정보 확인
- 빨간 원은 ISS 가시영역 (2000km)
- 색상별로 항공기 고도 구분
- OpenSky 계정으로 더 많은 데이터 접근

🔄 **팁**
- 자동 새로고침 활성화 권장
- 항공기 수를 줄이면 더 빨라집니다
- ISS는 90분마다 지구를 한 바퀴 돕니다

🐛 **문제 해결**
- 디버그 모드로 상세 정보 확인
- API 제한시 잠시 기다린 후 재시도
- 계정 등록으로 안정성 향상
""")

# API 상태 확인
st.sidebar.markdown("---")
st.sidebar.markdown("### 📡 API 상태")

# ISS API 상태
if iss_data:
    st.sidebar.success("🚀 ISS API: 정상")
else:
    st.sidebar.error("🚀 ISS API: 오류")

# OpenSky API 상태  
if aircraft_data:
    st.sidebar.success(f"✈️ OpenSky API: 정상 ({len(aircraft_data)}대)")
else:
    st.sidebar.error("✈️ OpenSky API: 오류")

# 데이터 출처
st.markdown("---")
st.markdown("""
**📡 데이터 출처**: 
- [Open Notify](http://open-notify.org/) (ISS 정보)
- [OpenSky Network](https://opensky-network.org/) (항공기 데이터)

**⚠️ 참고사항**: 
- OpenSky Network는 공개 API로 사용량 제한이 있습니다
- 무료 계정 등록시 더 안정적인 서비스 이용 가능
- 실시간 데이터는 15-30초 지연될 수 있습니다
""")

# 자동 새로고침
if auto_refresh:
    time.sleep(update_interval)
    st.rerun()