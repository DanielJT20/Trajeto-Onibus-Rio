# 🚌 Rastreamento de Ônibus Rio

Sistema web completo para rastreamento em tempo real de ônibus da cidade do Rio de Janeiro com detecção automática de desvios de rota.

## ✨ Características Principais

- 🗺️ **Mapa Interativo**: Visualização em tempo real com Leaflet.js
- 📡 **WebSocket em Tempo Real**: Atualização bidirecional via Socket.IO
- 🚌 **Rastreamento Múltiplo**: Acompanhe várias linhas simultaneamente
- 🤖 **Monitoramento Automático**: Seleção de linhas inicia rastreamento automaticamente
- ⚠️ **Detecção de Desvios**: Compara com rotas padrão históricas (tolerância: 500m)
- 🎨 **Indicadores Visuais**: 
  - ⚪ Normal (branco)
  - 🔴 Parado há muito tempo (opacidade 0.4, borda vermelha)
  - ⚠️ Desvio de rota (borda laranja, ícone ⚠️)
- 📊 **Interface Responsiva**: Sidebar organizada com múltiplas linhas

## 🏗️ Arquitetura

```
Trajeto-Onibus-Rio/
├── 🚀 PRINCIPAL
│   └── app_web.py                 # Aplicação Flask + SocketIO
│
├── 🔧 MÓDULOS
│   ├── config.py                  # Coleta dados da API
│   └── filtro.py                  # Processamento de GPS
│
├── 📊 UTILITÁRIOS
│   ├── analisar_rotas.py          # Análise de rotas (gera analise_rotas.json)
│   └── resumo_rotas.py            # Resumo das rotas
│
├── 🌐 WEB
│   └── templates/
│       └── index.html             # Interface web interativa
│
├── 💾 DADOS
│   └── analise_rotas.json         # Rotas padrão (gerado)
│
└── 📚 DOCUMENTAÇÃO
    ├── README.md                  # Este arquivo
    ├── COMECE_AQUI.md            # Guia rápido
    ├── ESTRUTURA.md              # Descrição detalhada
    └── requirements.txt          # Dependências
```

## 🚀 Início Rápido

### Pré-requisitos
- Python 3.10+
- pip (gerenciador de pacotes)

### 1. Instalação

```bash
# Clonar repositório
git clone https://github.com/seu-usuario/Trajeto-Onibus-Rio.git
cd Trajeto-Onibus-Rio

# Criar ambiente virtual (recomendado)
python -m venv .venv
.venv\Scripts\activate  # Windows
source .venv/bin/activate  # macOS/Linux

# Instalar dependências
pip install -r requirements.txt
```

### 2. Gerar Rotas Padrão (primeira vez - 1 hora)

```bash
# Coleta 1 hora de dados e gera rotas de referência
python analisar_rotas.py
```

Cria: `analise_rotas.json` (necessário para detecção de desvios)

### 3. Executar Aplicação

```bash
python app_web.py
```

Abra seu navegador: **http://localhost:5000**

## 📖 Como Usar

### Passo 1: Seleção de Linhas
1. Na barra lateral, clique nos botões das linhas desejadas
2. Múltiplas linhas podem ser selecionadas (elas se destacam em azul)
3. O monitoramento **inicia automaticamente** ao selecionar

### Passo 2: Visualização no Mapa
- Veja os ônibus em tempo real no mapa
- Cores consistentes identificam cada linha
- Clique em um marcador para ver detalhes do ônibus

### Passo 3: Análise de Status
- **Painel de Status**: Mostra contagem de ônibus e última atualização
- **Lista Lateral**: Agrupa ônibus por linha com informações detalhadas
- **Desvios Detectados**: Aparecem marcados com ⚠️ em laranja

## 🔧 Componentes Principais

### app_web.py (Servidor Web)
Aplicação Flask que:
- ✅ Integra Flask + Flask-SocketIO para comunicação em tempo real
- ✅ WebSocket bidirecional para atualização de dados
- ✅ Carrega rotas padrão e detecta desvios
- ✅ Fornece API para dados das linhas
- ✅ Simplifica rotas com algoritmo **Ramer-Douglas-Peucker (RDP)**
  - Remove pontos redundantes (~20m de tolerância)
  - Reduz ~100 pontos → ~20 pontos por rota
  - Melhora performance do mapa

### config.py (Coleta de Dados)
Busca dados que:
- Coleta dados da **API oficial de mobilidade do Rio**
- Trata timezone (Rio = GMT-3)
- Retorna dados dos últimos 20 minutos
- Campos: ordem, linha, lat, lon, velocidade, sentido, datahora

### filtro.py (Processamento)
Processa dados que:
- Filtra por linha selecionada
- Detecta **direção automática** (Leste/Oeste, bairros)
- Implementa **geofencing** de terminais
- Detecta paradas (velocidade = 0)

### analisar_rotas.py (Análise Offline)
Script especializado que:
- Coleta 1 hora de dados
- Agrupa por ônibus e sentido
- **Valida rotas**: apenas desenha se 2+ ônibus fizeram o mesmo trajeto
- Gera rotas padrão simplificadas
- Salva em `analise_rotas.json` para detecção de desvios

## 📡 Funcionamento Técnico

### Fluxo de Dados

```
┌──────────────────────────────────────┐
│   API Mobilidade RJ (Prefeitura)    │
└─────────────────┬────────────────────┘
                  ↓
           config.py (coleta)
                  ↓
           filtro.py (processa)
                  ↓
           app_web.py (análise)
           ├─ Carrega rotas padrão
           ├─ Calcula desvios
           ├─ Simplifica rotas (RDP)
           └─ Emite via WebSocket
                  ↓
         Socket.IO (bytes otimizados)
                  ↓
          Cliente JavaScript
           ├─ Mapkit Leaflet
           ├─ Atualização de marcadores
           └─ Renderização em tempo real
```

### Detecção de Desvios (Algoritmo)

1. **Carregamento**: Ao iniciar, carrega `analise_rotas.json` em memória
2. **Coleta**: A cada intervalo configurado, busca posição atual do ônibus
3. **Busca**: Encontra a rota padrão mais próxima pelo sentido
4. **Comparação**: Calcula distância perpendicular do ônibus até a rota
5. **Alerta**: Se **> 500m de desvio**, marca como `tem_desvio: true`

### Simplificação de Rotas (RDP)

Usa algoritmo **Ramer-Douglas-Peucker**:
- Remove pontos que estão muito próximos da linha reta
- Tolerância: 20 metros
- Resultado: Rotas mais limpas e performance melhorada
- Preserva precisão das curvas principais

## 🎨 Cores das Linhas

Mapeamento consistente em toda a interface:

| Linha | Cor | Linha | Cor |
|-------|-----|-------|-----|
| 006 | Azul | 553 | Verde Escuro |
| 007 | Verde | 554 | Azul Cinzento |
| 100 | Roxo | 557 | Roxo Escuro |
| 309 | Laranja | 565 | Rosa |
| 397 | Azul Escuro | 606 | Azul Claro |
| 638 | Verde Claro | 817 | Vermelho |
| LECD129 | Preto | | |

## 🐛 Troubleshooting

| Problema | Causa | Solução |
|----------|-------|---------|
| Sem dados no mapa | Conexão com internet | Verifique conexão dos tiles OpenStreetMap |
| "Socket não conectado" | Conexão WebSocket não pronta | Aguarde 3-5 segundos e tente novamente |
| Sem detecção de desvios | Arquivo não gerado | Execute `python analisar_rotas.py` |
| API não responde | API do Rio indisponível | API pode estar fora do ar, tente mais tarde |
| Mapa não carrega | CORS ou bloqueio | Verifique firewall/proxy |

## 📦 Dependências

```
Flask>=2.0.0              # Framework web
Flask-SocketIO>=5.0.0     # WebSocket em tempo real
Python-SocketIO>=5.0.0
Python-EngineIO>=4.0.0
Pandas>=1.3.0             # Processamento de dados
NumPy>=1.20.0
Requests>=2.25.0          # HTTP para API
Folium>=0.12.0            # Mapas (análise)
Pytz>=2021.1              # Timezone
Leaflet.js                # (via CDN no HTML)
```

Instalar todas: `pip install -r requirements.txt`

## 🔄 Intervalo de Atualização

Configurável na interface (padrão: 10 segundos):

| Intervalo | Uso | Observação |
|-----------|-----|-----------|
| **5s** | Alta frequência | Mais uso de recursos, atualização muito rápida |
| **10s** | Recomendado ⭐ | Balanço perfeito |
| **30s+** | Economia | Menor uso de recursos, atualizações mais lentas |

## 📊 Estrutura de Dados Retornada

Cada ônibus retorna via WebSocket:

```json
{
  "ordem": "12345",
  "linha": "006",
  "lat": -22.9035,
  "lon": -43.1750,
  "sentido": "Centro/Zona Sul",
  "velocidade": 25.5,
  "estacionado": false,
  "parado_muito_tempo": false,
  "rota": [[-22.90, -43.17], [-22.91, -43.17], ...],
  "tem_desvio": true,
  "distancia_desvio": 0.42,
  "cor": "blue",
  "atualizacao": "15:30:45"
}
```

## 🛡️ Privacidade e Dados

- ✅ Dados coletados da **API pública da Prefeitura RJ**
- ✅ Sem armazenamento permanente (cache apenas em memória)
- ✅ Análise de rotas é agregada (não identifica passageiros)
- ✅ Sem cookies ou rastreamento

## 🎯 Casos de Uso

- 📍 **Monitoramento em tempo real**: Selecione uma linha e acompanhe
- 📊 **Análise de desvios**: Detecte automaticamente desvios > 500m
- 🚨 **Alertas de parada**: Identifique ônibus parados 30+ minutos
- 🗺️ **Visualização de trajetos**: Veja rotas históricas com padrões
- 🔍 **Investigação de rotas**: Entenda padrões de circulação

## 📚 Documentação Complementar

- **[COMECE_AQUI.md](COMECE_AQUI.md)** - Guia em 3 passos
- **[ESTRUTURA.md](ESTRUTURA.md)** - Organização detalhada do projeto
- **Comentários no código** - Docstrings completas em cada função

## 🤝 Contribuindo

Issues e pull requests são bem-vindos!

## 📄 Licença

MIT - Use livremente

---

**Desenvolvido com ❤️ para a Cidade Maravilhosa**


## ⚠️ Troubleshooting

**Erro: "Module not found"**
- Verifique se está rodando na pasta correta
- Execute `pip install -r requirements.txt`

**API retorna erro 401/403**
- Verifique conexão com internet
- O endpoint pode estar temporariamente indisponível

**Mapa vazio**
- Necessário esperar atualização do intervalo
- Verifique se a linha existe (ex. "553")
- Teste com linha "009" que é mais ativa

**Widget não aparece**
- Execute em Google Colab ou Jupyter (não funciona em terminal puro)
- Instale: `pip install ipywidgets`

## 📦 Dependências

```
pandas>=1.0.0          # Processamento de dados
requests>=2.25.0       # HTTP requests
folium>=0.12.0         # Mapas interativos
pytz>=2020.1           # Timezone
ipywidgets>=7.6.0      # Widgets Jupyter (opcional)
IPython>=7.0.0         # Para display em Jupyter (opcional)
```

## 🔌 API de Dados

Endpoint: `https://dados.mobilidade.rio/gps/sppo`

Parâmetros:
- `dataInicial`: Começar em (formato: YYYY-MM-DD HH:MM:SS)
- `dataFinal`: Terminar em (formato: YYYY-MM-DD HH:MM:SS)

Resposta JSON contém:
- `latitude`/`longitude`: Coordenadas
- `velocidade`: Velocidade em km/h
- `linha`: Número da linha
- `ordem`: ID único do ônibus
- `datahora`: Timestamp em ms

## 💡 Exemplos de Uso

**Monitorar linha 553 continuamente:**
```python
from view_map import run_monitoring_panel
run_monitoring_panel()
# Na interface, selecione "553" e clique em "Parar" quando terminar
```

**Teste rápido:**
```python
from main import quick_test
quick_test("606")  # Testa linha 606
```

**Acesso direto ao dados:**
```python
from config import collect_data, tz_rio
from filtro import process_data

df = collect_data(20)  # 20 minutos
line_df, recent = process_data(df, "553", 5, tz_rio)
print(f"Ônibus: {len(line_df['ordem'].unique())}")
```

## 📝 Notas

- Horários sempre em RPO/Brasília (GMT-3)
- Dados refrescam a cada coleta
- Histórico limitado ao `time_window_minutes`
- Bairros detectados por geofencing (proximidade)

## 👨‍💻 Desenolvedor

- Trajeto Ônibus Rio v1.0
- Dados: Prefeitura do Rio/SPPO
- Sistema de integração automática