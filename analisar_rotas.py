#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
🗺️ ANÁLISE DE ROTAS - Determina as rotas padrão dos ônibus

Script de análise offline que:
1. Coleta 1 hora de dados de rastreamento
2. Agrupa pontos por linha e ônibus
3. Identifica rotas padrão apenas se mais de um ônibus fez o percurso
4. Simplifica e salva em analise_rotas.json

O arquivo gerado é usado por app_web.py para detectar desvios em tempo real.

Uso:
    python analisar_rotas.py
"""

import sys
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta, timezone
from collections import defaultdict
import json

sys.path.insert(0, str(Path(__file__).parent))

from config import collect_data, tz_rio, time_window_minutes
from filtro import process_data


def calcular_distancia(lat1, lon1, lat2, lon2):
    """
    Calcula distância entre dois pontos em km usando fórmula Haversine.
    
    Args:
        lat1, lon1: Coordenadas do ponto inicial
        lat2, lon2: Coordenadas do ponto final
    
    Returns:
        float: Distância em quilômetros
    """
    from math import radians, cos, sin, asin, sqrt
    
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    r = 6371
    return c * r


def simplificar_rota(pontos, distancia_minima=0.05):
    """
    Simplifica rota removendo pontos muito próximos.
    Mantém apenas pontos significativos.
    """
    if len(pontos) < 2:
        return pontos
    
    rota_simplificada = [pontos[0]]
    
    for ponto in pontos[1:]:
        ultimo = rota_simplificada[-1]
        dist = calcular_distancia(
            ultimo[0], ultimo[1],
            ponto[0], ponto[1]
        )
        
        if dist >= distancia_minima:
            rota_simplificada.append(ponto)
    
    return rota_simplificada


def agrupar_por_sentido(group_df):
    """
    Agrupa pontos por sentido (direção).
    Retorna dicionário com rotas por sentido.
    """
    rotas_por_sentido = defaultdict(list)
    
    for sentido in group_df['sentido'].unique():
        sentido_df = group_df[group_df['sentido'] == sentido].sort_values('dt')
        pontos = sentido_df[['lat', 'lon']].values.tolist()
        
        if pontos:
            rota_simplif = simplificar_rota(pontos)
            rotas_por_sentido[str(sentido)] = {
                'pontos': len(pontos),
                'distancia_km': sum([
                    calcular_distancia(
                        rota_simplif[i][0], rota_simplif[i][1],
                        rota_simplif[i+1][0], rota_simplif[i+1][1]
                    ) for i in range(len(rota_simplif)-1)
                ]),
                'pontos_rota': rota_simplif,
                'primeiro_ponto': pontos[0],
                'ultimo_ponto': pontos[-1]
            }
    
    return rotas_por_sentido


def filtrar_rotas_validadas(rotas_analise):
    """
    Filtra rotas: mantém apenas as rotas de sentidos que
    foram feitos por mais de um ônibus.
    
    Args:
        rotas_analise: dicionário com rotas agrupadas por linha e ônibus
    
    Returns:
        dict: rotas filtradas com apenas sentidos validados (2+ ônibus)
    """
    rotas_validadas = {}
    
    for linha, onibus_dict in rotas_analise.items():
        rotas_validadas[linha] = {}
        
        # Contar quantos ônibus fizeram cada sentido
        sentidos_freq = defaultdict(list)
        
        for ordem, rotas_sentido in onibus_dict.items():
            for sentido, rota_info in rotas_sentido.items():
                sentidos_freq[sentido].append((ordem, rota_info))
        
        # Manter apenas sentidos com 2+ ônibus
        for sentido, onibus_list in sentidos_freq.items():
            if len(onibus_list) >= 2:
                # Calcular rota média/consenso entre ônibus
                rota_validada = {
                    'quantidade_onibus': len(onibus_list),
                    'onibus': [ordem for ordem, _ in onibus_list],
                    'pontos_rota': onibus_list[0][1]['pontos_rota'],  # Usar rota do primeiro
                    'distancia_media': sum(info['distancia_km'] for _, info in onibus_list) / len(onibus_list),
                    'primeiro_ponto': onibus_list[0][1]['primeiro_ponto'],
                    'ultimo_ponto': onibus_list[0][1]['ultimo_ponto']
                }
                rotas_validadas[linha][sentido] = rota_validada
    
    return rotas_validadas


def analisar_linhas(linhas_list):
    """Analisa rotas para as linhas especificadas."""
    print("\n" + "="*80)
    print("🗺️  ANÁLISE DE ROTAS DOS ÔNIBUS")
    print("="*80)
    
    # Coletar dados
    print("\n📡 Coletando dados de rastreamento...")
    df_raw = collect_data(time_window_minutes)
    
    if df_raw.empty:
        print("❌ Nenhum dado coletado!")
        return
    
    print(f"✅ {len(df_raw)} pontos de rastreamento coletados")
    
    rotas_analise = {}
    
    # Processar cada linha
    for linha in linhas_list:
        print(f"\n" + "-"*80)
        print(f"📍 Analisando Linha {linha}")
        print("-"*80)
        
        line_df, _ = process_data(df_raw, str(linha), ping_interval_minutes=5, tz_rio=tz_rio)
        
        if line_df.empty:
            print(f"⚠️  Nenhum dado para linha {linha}")
            continue
        
        # Agrupar por ônibus (ordem)
        onibus_rotas = {}
        
        for ordem in sorted(line_df['ordem'].unique()):
            group = line_df[line_df['ordem'] == ordem].sort_values('dt')
            
            print(f"\n🚌 Ônibus {ordem}:")
            print(f"   • Pontos de rastreamento: {len(group)}")
            
            # Análise por sentido
            rotas_sentido = agrupar_por_sentido(group)
            
            for sentido, rota_info in rotas_sentido.items():
                print(f"   • Sentido: {sentido}")
                print(f"     - Pontos: {rota_info['pontos']}")
                print(f"     - Distância percorrida: {rota_info['distancia_km']:.2f} km")
                print(f"     - Início: ({rota_info['primeiro_ponto'][0]:.4f}, {rota_info['primeiro_ponto'][1]:.4f})")
                print(f"     - Fim: ({rota_info['ultimo_ponto'][0]:.4f}, {rota_info['ultimo_ponto'][1]:.4f})")
            
            onibus_rotas[str(ordem)] = rotas_sentido
        
        rotas_analise[str(linha)] = onibus_rotas
        
        print(f"\n✅ Linha {linha}: {len(onibus_rotas)} ônibus analisados")
    
    # Filtrar rotas: apenas sentidos feitos por 2+ ônibus
    print("\n" + "="*80)
    print("🔍 Filtrando rotas validadas (apenas sentidos com 2+ ônibus)...")
    print("="*80)
    
    rotas_validadas = filtrar_rotas_validadas(rotas_analise)
    
    # Salvar resultado em JSON
    print("\n" + "="*80)
    print("💾 Salvando análise...")
    print("="*80)
    
    resultado = {
        'timestamp': datetime.now(tz_rio).isoformat(),
        'periodo_horas': time_window_minutes / 60,
        'total_pontos': len(df_raw),
        'rotas': rotas_validadas  # Usa rotas validadas
    }
    
    with open('analise_rotas.json', 'w', encoding='utf-8') as f:
        # Converter pontos para formato serializable
        def converter(obj):
            if isinstance(obj, np.ndarray):
                return obj.tolist()
            raise TypeError(f"Object of type {type(obj)} is not JSON serializable")
        
        json.dump(resultado, f, ensure_ascii=False, indent=2, default=converter)
    
    print("✅ Análise salva em: analise_rotas.json")
    
    # Resumo
    print("\n" + "="*80)
    print("📊 RESUMO DA ANÁLISE VALIDADA")
    print("="*80)
    
    for linha, sentidos_dict in rotas_validadas.items():
        print(f"\n📍 Linha {linha}:")
        if not sentidos_dict:
            print(f"   ⚠️  Nenhuma rota validada (nenhum sentido feito por 2+ ônibus)")
        else:
            print(f"   ✅ Sentidos validados: {len(sentidos_dict)}")
            for sentido, rota_info in sentidos_dict.items():
                qtd = rota_info['quantidade_onibus']
                onibus_ids = ', '.join(rota_info['onibus'])
                dist = rota_info['distancia_media']
                print(f"     • {sentido}: {qtd} ônibus ({onibus_ids}) - {dist:.2f} km em média")
    
    print("\n" + "="*80 + "\n")
    
    return rotas_validadas


def main():
    """Função principal."""
    print("\n" + "="*80)
    print("🗺️  ANÁLISE DE ROTAS - SISTEMA DE RASTREAMENTO DE ÔNIBUS")
    print("="*80)
    
    linhas_disponiveis = ["006", "007", "100", "309", "397", "553", "554", "557", "565", "606", "638", "817", "LECD129"]
    
    # Usar todas as linhas por padrão
    linhas_selecionadas = linhas_disponiveis
    
    print(f"\n✅ Analisando todas as linhas: {', '.join(linhas_selecionadas)}\n")
    
    analisar_linhas(linhas_selecionadas)


if __name__ == '__main__':
    main()
