#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Resumo da análise de rotas
"""

import json

data = json.load(open('analise_rotas.json'))

print("\n" + "="*80)
print("📊 RESUMO DA ANÁLISE DE ROTAS")
print("="*80)

linhas = list(data['rotas'].keys())
print(f"\n📍 Linhas analisadas: {sorted(linhas)}")

total_onibus = 0
total_rotas = 0
resumo_por_linha = {}

for linha in sorted(linhas):
    onibus_dict = data['rotas'][linha]
    num_onibus = len(onibus_dict)
    num_rotas = sum(len(rotas) for rotas in onibus_dict.values())
    
    total_onibus += num_onibus
    total_rotas += num_rotas
    
    resumo_por_linha[linha] = {
        'onibus': num_onibus,
        'rotas': num_rotas
    }
    
    print(f"\n📍 LINHA {linha}:")
    print(f"   • Ônibus únicos: {num_onibus}")
    print(f"   • Rotas identificadas: {num_rotas}")
    
    # Mostrar sentidos mais comuns
    sentidos = {}
    for rotas in onibus_dict.values():
        for sentido in rotas.keys():
            sentidos[sentido] = sentidos.get(sentido, 0) + 1
    
    if sentidos:
        print(f"   • Sentidos:")
        for sentido, freq in sorted(sentidos.items(), key=lambda x: x[1], reverse=True):
            print(f"     - {sentido}: {freq} ônibus")

print("\n" + "="*80)
print("📈 TOTAIS")
print("="*80)
print(f"Total de ônibus analisados: {total_onibus}")
print(f"Total de rotas identificadas: {total_rotas}")
print(f"Período de análise: {data['periodo_horas']:.1f} horas")
print(f"Pontos de rastreamento: {data['total_pontos']:,}")

print("\n✅ ARQUIVOS GERADOS:")
print("   📄 analise_rotas.json - Dados completos das rotas")
print("   🗺️  mapa_rotas.html - Mapa interativo com todas as rotas")

print("\n" + "="*80 + "\n")
