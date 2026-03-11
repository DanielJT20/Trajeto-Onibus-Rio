#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
🚌 APLICAÇÃO WEB - RASTREAMENTO DE ÔNIBUS RIO
Fornece interface web interativa para rastreamento em tempo real de ônibus
com atualização via WebSocket e detecção automática de desvios de rota.

Características principais:
- Mapa interativo com Leaflet.js mostrando posição em tempo real dos ônibus
- Seleção múltipla de linhas com monitoramento automático
- Detecção de desvios comparando posição com rotas padrão históricas
- Indicadores visuais para ônibus parados e com desvios
- WebSocket para atualização bidirecional em tempo real
"""

import sys
import json
import threading
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from math import radians, cos, sin, asin, sqrt
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit, join_room, leave_room

sys.path.insert(0, str(Path(__file__).parent))

from config import collect_data, tz_rio, time_window_minutes
from filtro import process_data

# ============================================================================
# CONFIGURAÇÃO INICIAL
# ============================================================================

# Inicializar Flask e SocketIO
app = Flask(__name__)
app.config['SECRET_KEY'] = 'trajeto-onibus-rio-secret'
socketio = SocketIO(app, cors_allowed_origins="*")

# Linhas disponíveis para monitoramento
LINHAS_DISPONIVEIS = ["006", "007", "100", "309", "397", "553", "554", "557", "565", "606", "638", "817", "LECD129"]

# Armazenar conexões ativas de monitoramento
active_monitors = {}

# Mapear cores consistentes por linha (usado em mapa e interface)
LINHA_COLORS = {
    "006": "blue",
    "007": "green",
    "100": "purple",
    "309": "orange",
    "397": "darkblue",
    "553": "darkgreen",
    "554": "cadetblue",
    "557": "darkpurple",
    "565": "pink",
    "606": "lightblue",
    "638": "lightgreen",
    "817": "red",
    "LECD129": "black"
}

# Cache das rotas padrão carregadas do arquivo analise_rotas.json
rotas_padrao_cache = {}

# ============================================================================
# FUNÇÕES AUXILIARES
# ============================================================================

def get_color_for_line(linha):
    """Retorna cor consistente para a linha."""
    return LINHA_COLORS.get(str(linha), "blue")


def calcular_distancia(lat1, lon1, lat2, lon2):
    """Calcula distância em km entre dois pontos usando fórmula Haversine."""
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    r = 6371
    return c * r


def simplificar_rota(pontos, tolerancia_km=0.05):
    """
    Simplifica rota usando algoritmo de Ramer-Douglas-Peucker.
    Remove pontos que estão muito próximos da linha reta entre seus vizinhos.
    tolerancia_km: distância máxima permitida entre ponto e linha simplificada (em km).
    """
    if len(pontos) <= 2:
        return pontos
    
    def distancia_ponto_linha(ponto, ponto_inicio, ponto_fim):
        """Calcula distância perpendicular de um ponto a uma linha."""
        lat_p, lon_p = ponto
        lat_i, lon_i = ponto_inicio
        lat_f, lon_f = ponto_fim
        
        # Converter para radianos
        lat_p, lon_p = radians(lat_p), radians(lon_p)
        lat_i, lon_i = radians(lat_i), radians(lon_i)
        lat_f, lon_f = radians(lat_f), radians(lon_f)
        
        # Usar esfera para cálculo
        dlat_if = lat_f - lat_i
        dlon_if = lon_f - lon_i
        dlat_ip = lat_p - lat_i
        dlon_ip = lon_p - lon_i
        
        # Projeção paramétrica
        num = dlat_if * dlat_ip + dlon_if * dlon_ip
        den = dlat_if * dlat_if + dlon_if * dlon_if
        
        if den == 0:
            return calcular_distancia(lat_p, lon_p, lat_i, lon_i)
        
        t = max(0, min(1, num / den))
        
        # Ponto mais próximo na linha
        lat_proj = lat_i + t * dlat_if
        lon_proj = lon_i + t * dlon_if
        
        return calcular_distancia(lat_p, lon_p, lat_proj, lon_proj)
    
    def rdp(pontos_seg, tolerancia):
        """Recursivamente simplifica usando Ramer-Douglas-Peucker."""
        if len(pontos_seg) <= 2:
            return pontos_seg
        
        # Encontrar ponto com maior distância da linha
        distancia_max = 0
        indice_max = 0
        
        for i in range(1, len(pontos_seg) - 1):
            dist = distancia_ponto_linha(pontos_seg[i], pontos_seg[0], pontos_seg[-1])
            if dist > distancia_max:
                distancia_max = dist
                indice_max = i
        
        # Se distância máxima é maior que tolerância, dividir e recursivamente simplificar
        if distancia_max > tolerancia:
            seg1 = rdp(pontos_seg[:indice_max + 1], tolerancia)
            seg2 = rdp(pontos_seg[indice_max:], tolerancia)
            return seg1[:-1] + seg2
        else:
            return [pontos_seg[0], pontos_seg[-1]]
    
    return rdp(pontos, tolerancia_km)


def carregar_rotas_padrao():
    """
    Carrega rotas padrão do arquivo JSON gerado por analisar_rotas.py.
    
    O arquivo analise_rotas.json contém dados históricos de rotas para cada
    linha e sentido, obtidos de 1 hora de rastreamento (apenas sentidos com 2+ ônibus).
    
    Retorna:
        bool: True se carregou com sucesso, False caso contrário
    """
    global rotas_padrao_cache
    
    arquivo = Path('analise_rotas.json')
    if arquivo.exists():
        try:
            with open(arquivo, 'r', encoding='utf-8') as f:
                dados = json.load(f)
                rotas_padrao_cache = dados.get('rotas', {})
                print(f"✅ Rotas padrão carregadas: {len(rotas_padrao_cache)} linhas")
                return True
        except Exception as e:
            print(f"⚠️  Erro ao carregar rotas padrão: {e}")
            return False
    else:
        print("⚠️  Arquivo analise_rotas.json não encontrado")
        return False


def encontrar_rota_padrao_mais_proxima(linha, sentido_atual, lat_atual, lon_atual):
    """
    Encontra a rota padrão mais próxima para o ônibus e compara a posição atual.
    
    Compara a posição atual do ônibus com as rotas padrão armazenadas para
    detectar se ele está desviando de sua rota normal.
    
    Args:
        linha: Número da linha do ônibus
        sentido_atual: Sentido atual do trajeto
        lat_atual: Latitude atual do ônibus
        lon_atual: Longitude atual do ônibus
    
    Retorna:
        tuple: (rota_padrao, distancia_desvio_km)
    """
    if str(linha) not in rotas_padrao_cache:
        return None, None
    
    onibus_rotas = rotas_padrao_cache[str(linha)]
    distancia_minima = float('inf')
    rota_mais_proxima = None
    
    for onibus, rotas_sentido in onibus_rotas.items():
        for sentido, rota_info in rotas_sentido.items():
            pontos_rota = rota_info.get('pontos_rota', [])
            
            if not pontos_rota:
                continue
            
            # Calcular distância até o ponto mais próximo da rota
            for ponto in pontos_rota:
                dist = calcular_distancia(lat_atual, lon_atual, ponto[0], ponto[1])
                if dist < distancia_minima:
                    distancia_minima = dist
                    rota_mais_proxima = {
                        'sentido': sentido,
                        'pontos': pontos_rota,
                        'distancia_ate_rota': dist
                    }
    
    return rota_mais_proxima, distancia_minima


def format_datetime_for_json(dt):
    """Converte datetime para string JSON-serializable."""
    if dt is None:
        return None
    return dt.isoformat()


def get_buses_data_multiple(linhas, intervalo=10):
    """Coleta e processa dados de múltiplas linhas."""
    try:
        # Coletar dados
        df_raw = collect_data(intervalo)
        
        if df_raw.empty:
            return None, "Nenhum dado coletado"
        
        all_buses = {
            'timestamp': datetime.now(tz_rio).isoformat(),
            'buses': [],
            'linhas_monitoradas': [],
            'total_registros': 0,
            'total_onibus': 0,
            'center': {
                'lat': -22.9068,
                'lon': -43.1729
            }
        }
        
        # Processar cada linha
        for linha in linhas:
            line_df, recent_df = process_data(df_raw, str(linha), ping_interval_minutes=5, tz_rio=tz_rio)
            
            if not line_df.empty:
                all_buses['linhas_monitoradas'].append(str(linha))
                all_buses['total_registros'] += len(line_df)
                all_buses['total_onibus'] += len(line_df['ordem'].unique())
                
                # Atualizar centro do mapa
                if not recent_df.empty:
                    all_buses['center']['lat'] = float(recent_df['lat'].mean())
                    all_buses['center']['lon'] = float(recent_df['lon'].mean())
                else:
                    all_buses['center']['lat'] = float(line_df['lat'].mean())
                    all_buses['center']['lon'] = float(line_df['lon'].mean())
                
                # Cor consistente para a linha
                linha_color = get_color_for_line(str(linha))
                
                # Preparar dados dos ônibus
                five_min_ago = datetime.now(timezone.utc).astimezone(tz_rio) - timedelta(minutes=5)
                thirty_min_ago = datetime.now(timezone.utc).astimezone(tz_rio) - timedelta(minutes=30)
                
                for ordem, group in line_df.groupby('ordem'):
                    group = group.sort_values('dt')
                    
                    # Rota (pontos anteriores) - simplificada com RDP
                    route_points = group[['lat', 'lon']].values.tolist()
                    route_points = simplificar_rota(route_points, tolerancia_km=0.02)  # 20 metros de tolerância

                    
                    # Ponto mais recente
                    recent_points = group[group['dt'] >= five_min_ago]
                    if not recent_points.empty:
                        latest = recent_points.iloc[-1]
                        is_parked = bool((group['velocidade'].astype(float) == 0).all())
                        
                        # Verificar se está parado há muito tempo (30min+)
                        is_long_parked = False
                        if is_parked and len(group) > 0:
                            first_record = group.iloc[0]['dt']
                            if first_record < thirty_min_ago:
                                is_long_parked = True
                        
                        # Detectar desvio da rota padrão
                        rota_padrao, distancia_desvio = encontrar_rota_padrao_mais_proxima(
                            str(linha),
                            str(latest.get('sentido', 'Indeterminado')),
                            float(latest['lat']),
                            float(latest['lon'])
                        )
                        
                        tem_desvio = False
                        if distancia_desvio is not None and distancia_desvio > 0.5:  # 500 metros
                            tem_desvio = True
                        
                        bus_info = {
                            'ordem': str(ordem),
                            'linha': str(linha),
                            'lat': float(latest['lat']),
                            'lon': float(latest['lon']),
                            'sentido': str(latest.get('sentido', 'Indeterminado')),
                            'velocidade': float(latest['velocidade']),
                            'estacionado': is_parked,
                            'parado_muito_tempo': is_long_parked,
                            'atualizacao': str(latest['dt'].strftime('%H:%M:%S')),
                            'cor': linha_color,
                            'rota': [[float(lat), float(lon)] for lat, lon in route_points],
                            'tem_desvio': tem_desvio,
                            'distancia_desvio': float(distancia_desvio) if distancia_desvio else 0
                        }
                        all_buses['buses'].append(bus_info)
        
        if not all_buses['buses']:
            return None, "Nenhum ônibus encontrado para as linhas selecionadas"
        
        return all_buses, None
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return None, str(e)


@app.route('/')
def index():
    """Página principal."""
    return render_template('index.html', linhas=LINHAS_DISPONIVEIS)


@app.route('/api/linhas')
def api_linhas():
    """API: Retorna linhas disponíveis."""
    return jsonify(LINHAS_DISPONIVEIS)


@app.route('/api/dados/<linha>')
def api_dados(linha):
    """API: Retorna dados da linha."""
    data, error = get_buses_data(linha)
    if error:
        return jsonify({'error': error}), 500
    return jsonify(data)


@socketio.on('connect')
def handle_connect():
    """Conectar ao servidor."""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 🔗 Cliente conectado")
    emit('response', {'data': 'Conectado ao servidor'})


@socketio.on('disconnect')
def handle_disconnect():
    """Desconectar do servidor."""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 📴 Cliente desconectado")
    
    # Parar monitoramento se havia
    for linha in list(active_monitors.keys()):
        if active_monitors[linha].get('sid') == request.sid:
            active_monitors[linha]['ativo'] = False
            del active_monitors[linha]


@socketio.on('start_monitoring')
def handle_start_monitoring(data):
    """Inicia monitoramento de múltiplas linhas."""
    from flask import request as flask_request
    
    linhas = data.get('linhas', [])
    intervalo = data.get('intervalo', 10)
    
    if not linhas:
        emit('error', {'message': 'Selecione pelo menos uma linha'})
        return
    
    room_id = flask_request.sid
    monitor_id = 'multi_' + '_'.join(linhas)
    
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 📍 Monitorando linhas: {', '.join(linhas)}")
    
    # Parar monitoramentos anteriores
    for key in list(active_monitors.keys()):
        active_monitors[key]['ativo'] = False
        del active_monitors[key]
    
    # Iniciar novo monitoramento
    active_monitors[monitor_id] = {
        'ativo': True,
        'intervalo': intervalo,
        'sid': room_id,
        'thread': None,
        'linhas': linhas
    }
    
    # Iniciar thread de atualização
    def monitor_loop(room, monitor_linhas):
        while active_monitors[monitor_id]['ativo']:
            try:
                bus_data, error = get_buses_data_multiple(monitor_linhas, intervalo)
                
                if error:
                    socketio.emit('error', {'message': error}, room=room)
                else:
                    socketio.emit('update_mapa', bus_data, room=room)
                
                # Aguardar antes da próxima atualização
                time.sleep(active_monitors[monitor_id]['intervalo'])
                
            except Exception as e:
                print(f"❌ Erro no monitoramento: {e}")
                socketio.emit('error', {'message': str(e)}, room=room)
                break
    
    # Executar em thread separada
    thread = threading.Thread(target=monitor_loop, args=(room_id, linhas), daemon=True)
    thread.start()
    active_monitors[monitor_id]['thread'] = thread
    
    emit('monitoring_started', {'linhas': linhas})


@socketio.on('stop_monitoring')
def handle_stop_monitoring():
    """Para o monitoramento."""
    for linha in list(active_monitors.keys()):
        active_monitors[linha]['ativo'] = False
        del active_monitors[linha]
    emit('monitoring_stopped')
    print(f"[{datetime.now().strftime('%H:%M:%S')}] ⛔ Monitoramento parado")


def main():
    """Função principal."""
    print("\n" + "="*70)
    print("🚌 APLICAÇÃO WEB - RASTREAMENTO DE ÔNIBUS RIO")
    print("="*70)
    print("\n📍 Linhas disponíveis:")
    for i, linha in enumerate(LINHAS_DISPONIVEIS, 1):
        print(f"  {i:2d}. {linha}")
    
    # Carregar rotas padrão
    print("\n📂 Carregando rotas padrão...")
    if not carregar_rotas_padrao():
        print("⚠️  Continuando sem rotas padrão (sem detecção de desvios)")
    
    print("\n" + "="*70)
    print("🌐 Iniciando servidor web...")
    print("="*70)
    print("\n✅ Abra seu navegador em:")
    print("   👉 http://localhost:5000")
    print("\n📌 Para parar: pressione Ctrl+C")
    print("="*70 + "\n")
    
    # Iniciar servidor
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)


if __name__ == '__main__':
    main()
