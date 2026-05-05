# 🎮 GC Analytics — Análise de Desempenho no CS2

> Projeto acadêmico de Análise e Visualização de Dados  
> Dados reais coletados via Gamers Club API

![Dashboard Preview](https://img.shields.io/badge/status-ativo-22c55e?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10+-3b82f6?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0-f04a24?style=flat-square&logo=flask&logoColor=white)
![Chrome Extension](https://img.shields.io/badge/Chrome-Extension-f59e0b?style=flat-square&logo=googlechrome&logoColor=white)

---

## 📌 Sobre o projeto

Este projeto coleta partidas reais do **Gamers Club** (plataforma competitiva de CS2) e aplica técnicas de **análise exploratória de dados (EDA)**, **estatística descritiva** e **visualização de dados** para responder perguntas concretas sobre desempenho:

- **Em qual mapa tenho melhor desempenho e por quê?**
- **Meu K/D influencia na vitória?** *(com testes de hipótese)*
- **Estou evoluindo ao longo do tempo?** *(regressão linear no rating)*

---

## 🔬 Métodos aplicados

| Técnica | Aplicação |
|---|---|
| Estatística Descritiva | Média, mediana, desvio padrão, IQR, assimetria, curtose |
| Teste de Normalidade | Shapiro-Wilk em kills, K/D e RP |
| Comparação de grupos | Mann-Whitney U (vitória vs derrota) |
| Correlação | Pearson e Spearman entre variáveis |
| Regressão Linear | Tendência do rating ao longo das partidas |
| Regressão Linear Múltipla | Predição de vitória a partir de K/D e kills |
| Visualização | Histogramas, KDE, boxplots, scatter plots, heatmaps |

---

## 🛠️ Tecnologias

**Back-end (análise)**
- Python 3.10+
- pandas, numpy, scipy
- Flask (servidor local)

**Front-end (dashboard)**
- HTML + CSS + JavaScript
- Chart.js 4.4

**Coleta de dados**
- Chrome Extension (Manifest V3)
- Gamers Club API (não documentada)

---

## 📁 Estrutura do projeto

```
gc_extension/
├── manifest.json       # Configuração da extensão Chrome
├── popup.html          # Interface da extensão
├── popup.js            # Coleta e orquestra os dados
├── server.py           # Servidor Flask + análise estatística + dashboard
├── config.example.js   # Template de configuração
└── .gitignore
```

---

## 🚀 Como usar

### 1. Clone o repositório

```bash
git clone https://github.com/seu-usuario/gc-analytics.git
cd gc-analytics
```

### 2. Instale as dependências Python

```bash
pip install flask pandas numpy scipy
```

### 3. Instale a extensão no Chrome

1. Acesse `chrome://extensions`
2. Ative o **Modo desenvolvedor**
3. Clique em **Carregar sem compactação**
4. Selecione a pasta `gc_extension`

### 4. Rode o servidor

```bash
python server.py
```

### 5. Colete e analise

1. Acesse [gamersclub.com.br](https://gamersclub.com.br) e faça login
2. Clique no ícone da extensão 🧩 na barra do Chrome
3. Escolha o período e clique em **▶ Coletar e Analisar**
4. O dashboard abre automaticamente em `http://localhost:5001/dashboard`

---

## 📊 Dashboard

O dashboard é dividido em 5 abas:

| Aba | Conteúdo |
|---|---|
| **Visão Geral** | KPIs principais, evolução de RP, win rate móvel, tendência de rating |
| **Análise de Mapas** | Ranking por K/D e WR, boxplot, p-valor por mapa |
| **KD & Vitória** | Testes de hipótese, scatter plot, regressão, effect size |
| **Estatísticas** | Descritiva completa, distribuições com KDE, matriz de correlação |
| **Histórico** | Tabela completa de todas as partidas coletadas |

---

## ⚠️ Desafios técnicos

O maior obstáculo do projeto foi a **ausência de API pública** no Gamers Club. Qualquer requisição feita fora do domínio `gamersclub.com.br` retorna `403 — Host not in allowlist`, bloqueando abordagens como Python puro, proxy Flask e cookies manuais.

A solução foi construir uma **extensão Chrome (Manifest V3)** que executa as requisições dentro do próprio navegador, no contexto autenticado da página. O browser age como se fosse o usuário navegando normalmente — os dados são então enviados ao servidor Python local para processamento.

---

## 🚧 Limitações e trabalho futuro

- **Comparação entre jogadores:** a API do GC não expõe o histórico de outros perfis de forma pública — o endpoint retorna sempre os dados do jogador autenticado, independente do ID passado. Uma solução futura seria cada jogador exportar seus próprios dados e importar no dashboard para comparação.

- **Dados em tempo real:** o dashboard é gerado a partir de uma coleta pontual. Ainda não há atualização automática.

---

## ⚠️ Aviso

Este projeto usa a API interna não documentada do Gamers Club **exclusivamente para fins acadêmicos**. Nenhum dado é armazenado em servidores externos — tudo roda localmente na sua máquina.

---

## 📄 Licença

MIT — sinta-se livre para usar, modificar e compartilhar.
