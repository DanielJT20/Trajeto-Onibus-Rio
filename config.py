"""
Módulo de Configuração - Coleta de Dados

Responsável por coletar dados de rastreamento GPS de ônibus diretamente
da API de dados abertos da Prefeitura do Rio de Janeiro.
"""

import requests
import pandas as pd
import pytz
from datetime import datetime, timedelta, timezone
import urllib.parse

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

# Fuso horário Rio de Janeiro (GMT-3)
tz_rio = pytz.timezone('America/Sao_Paulo')

# Intervalo de tempo para coleta (em minutos)
# Otimizado para 60 minutos (1 hora) para melhor precisão das rotas
time_window_minutes = 60

# URL da API de dados de mobilidade da Prefeitura RJ
base_url = "https://dados.mobilidade.rio/gps/sppo"


def collect_data(time_window_minutes):
    """
    Coleta dados de rastreamento GPS da API da Prefeitura RJ.
    
    Args:
        time_window_minutes: Quantos minutos no passado buscar dados
    
    Returns:
        pd.DataFrame: DataFrame com dados brutos de GPS ou None em caso de erro
        
    Campos retornados:
        - ordem: ID único do ônibus
        - linha: Número da linha
        - latitude/longitude: Posição GPS
        - velocidade: Em km/h
        - sentido: Direção do trajeto
        - datahora: Timestamp do rastreamento
    """
    global df_raw  # Necessário para que df_raw seja acessível globalmente
    utc_now = datetime.now(timezone.utc)
    current_time_rio = utc_now.astimezone(tz_rio)
    one_hour_ago = current_time_rio - timedelta(minutes=time_window_minutes)

    params = {
        'dataInicial': one_hour_ago.strftime('%Y-%m-%d %H:%M:%S'),
        'dataFinal': current_time_rio.strftime('%Y-%m-%d %H:%M:%S')
    }
    final_url = f"{base_url}?{urllib.parse.urlencode(params)}"

    print(f"Buscando dados de: {params['dataInicial']} até {params['dataFinal']} ({time_window_minutes} min)... ")
    try:
        response = requests.get(final_url, timeout=15)
        if response.status_code == 200:
            df_raw = pd.DataFrame(response.json())
            print(f"Sucesso! {len(df_raw)} registros coletados.")
            return df_raw
        else:
            print(f"Erro na API: {response.status_code}")
            return pd.DataFrame()
    except Exception as e:
        print(f"Erro de conexão: {e}. Tente rodar a célula novamente em instantes.")
        return pd.DataFrame()