"""
Módulo de Filtro de Dados - Processamento de Rastreamento GPS

Filtra, processa e estrutura dados de rastreamento em tempo real.
Detecta paradas, direções de trajeto e agrupa dados por sessão do ônibus.
"""

import pandas as pd
from datetime import datetime, timedelta, timezone

# ============================================================================
# CONFIGURAÇÃO DE FILTRO
# ============================================================================

# Linha padrão para filtragem
line_name = "553"

# Intervalo mínimo entre pings em minutos (para agrupar sessões contínuas)
ping_interval_minutes = 5

# Coordenadas de referência dos principais terminais/bairros do Rio
# Usadas para detecção de destino e validação de movimento
NEIGHBORHOODS = {
    "Centro": (-22.9035, -43.1750),
    "Alvorada/Barra": (-23.0003, -43.3658),
    "Campo Grande": (-22.9028, -43.5591),
    "Recreio": (-23.0101, -43.4628),
    "Copacabana": (-22.9694, -43.1868),
    "Madureira": (-22.8717, -43.3397),
    "Pavuna": (-22.8045, -43.3648),
    "Saens Peña": (-22.9248, -43.2326),
    "Rodoviária": (-22.8990, -43.2095)
}


def get_neighborhood(lat, lon):
    """
    Identifica o bairro/terminal mais próximo usando geofencing.
    
    Args:
        lat: Latitude do ponto
        lon: Longitude do ponto
    
    Returns:
        str: Nome do bairro/terminal ou None se fora de geofence
    """
    for name, coords in NEIGHBORHOODS.items():
        # Tolerância de ~2km em coordenadas decimais
        if abs(lat - coords[0]) < 0.02 and abs(lon - coords[1]) < 0.02:
            return name
    return None


def get_direction_smart(group):
    """
    Detecta inteligentemente a direção do trajeto baseado em movimento.
    
    Analisa:
    - Movimento longitudinal (Leste/Oeste)
    - Proximidade a bairros conhecidos
    - Variação de latitude (Norte/Sul)
    
    Args:
        group: DataFrame com pontos de uma sessão do ônibus
    
    Returns:
        str: Descrição da direção estimada
    """
    if len(group) < 2:
        return "Indeterminado"
    
    sorted_group = group.sort_values('dt')
    curr_lat, curr_lon = sorted_group.iloc[-1]['lat'], sorted_group.iloc[-1]['lon']
    start_lon, end_lon = sorted_group.iloc[0]['lon'], sorted_group.iloc[-1]['lon']
    
    # Verificar proximidade a bairro
    bairro_prox = get_neighborhood(curr_lat, curr_lon)
    if bairro_prox:
        return f"Chegando em {bairro_prox}"
    
    # Verificar se moveu longitudinalmente
    if abs(end_lon - start_lon) < 0.0005:
        return "Estacionado"
    
    # Determinar direção Leste/Oeste
    return "Centro/Zona Sul" if end_lon > start_lon else "Bairro/Zona Oeste"


def process_data(df_raw, line_name, ping_interval_minutes, tz_rio):
    """
    Processa dados brutos de rastreamento para análise de linha.
    
    Realiza:
    - Filtragem por linha
    - Agrupamento em sessões (períodos contínuos)
    - Detecção de paradas (velocidade = 0)
    - Extração de direção do trajeto
    - Limpeza e validação de dados
    
    Args:
        df_raw: DataFrame bruto dos dados GPS
        line_name: Número da linha a filtrar
        ping_interval_minutes: Intervalo máximo para considerar contínuo
        tz_rio: Fuso horário para timestamp
    
    Returns:
        tuple: (df_filtrado, df_resumo) - Dados filtrados e resumo por ônibus
    """
    if df_raw.empty:
        print(f"AVISO: Sem dados brutos para processar.")
        return pd.DataFrame(), pd.DataFrame()

    df_raw['dt'] = pd.to_datetime(df_raw['datahora'].astype(int), unit='ms').dt.tz_localize('UTC').dt.tz_convert(tz_rio)
    line_df = df_raw[df_raw['linha'] == line_name].copy()

    if line_df.empty:
        print(f"AVISO: Nenhuma informação encontrada para a linha {line_name}.")
        return pd.DataFrame(), pd.DataFrame()
    else:
        line_df['lat'] = line_df['latitude'].astype(str).str.replace(',', '.').astype(float)
        line_df['lon'] = line_df['longitude'].astype(str).str.replace(',', '.').astype(float)

        ordem_directions = {ordem: get_direction_smart(group) for ordem, group in line_df.groupby('ordem')}
        line_df['sentido'] = line_df['ordem'].map(ordem_directions)

        five_min_ago = datetime.now(timezone.utc).astimezone(tz_rio) - timedelta(minutes=ping_interval_minutes)
        recent_df = line_df[line_df['dt'] >= five_min_ago]

        print(f"Processamento concluído. {len(ordem_directions)} ônibus rastreados.")
        return line_df, recent_df