# 🎬 Monitor de Legendas

Script Python que monitora automaticamente uma pasta de vídeos e baixa legendas em português do OpenSubtitles.

Usa **watchdog** para monitoramento em tempo real e **SQLite** para rastrear tentativas, evitando buscas repetidas desnecessárias.

## ✨ Features

- 🔍 **Busca automática** de legendas em português (PT-BR)
- 👁️ **Monitoramento em tempo real** com watchdog
- 💾 **Banco SQLite** para rastrear tentativas e evitar duplicados
- 🔄 **Retry automático** após 7 dias para arquivos sem legenda
- 📊 **Estatísticas** detalhadas de buscas
- ⚡ **Rate limiting** inteligente para evitar bloqueios
- 🎯 **Controle fino** com comandos para reset e força nova busca

## 📋 Requisitos

- Python 3.8+
- [uv](https://github.com/astral-sh/uv) (gerenciador de pacotes Python)

As dependências Python são instaladas automaticamente pelo UV:
- `subliminal` - Busca de legendas
- `watchdog` - Monitoramento de arquivos
- `babelfish` - Suporte a idiomas

## 🚀 Instalação

### 1. Clonar repositório

```bash
git clone https://github.com/levyvix/monitor-legendas.git
cd monitor-legendas
```

### 2. Tornar script executável

```bash
chmod +x monitor-legendas.py
```

### 3. Copiar para ~/.local/bin (opcional, mas recomendado)

```bash
cp monitor-legendas.py ~/.local/bin/
```

### 4. Configurar aliases no ZSH (opcional)

Adicione ao seu `~/.zshrc`:

```bash
# Monitor de Legendas
alias monitor-legendas='uv run --with subliminal --with watchdog --with babelfish ~/.local/bin/monitor-legendas.py'
alias legendas-stats='uv run --with subliminal --with watchdog --with babelfish ~/.local/bin/monitor-legendas.py --stats'
alias legendas-reset='uv run --with subliminal --with watchdog --with babelfish ~/.local/bin/monitor-legendas.py --reset'
```

Depois recarregue:
```bash
source ~/.zshrc
```

## 📖 Uso Básico

### Configurar pasta monitorada

Edite a linha 37 do script para apontar para sua pasta de vídeos:

```python
VIDEO_DIR = Path("/home/seu-usuario/Videos/viu")  # Altere aqui
```

### Executar

**Usando alias (recomendado):**
```bash
monitor-legendas
```

**Sem alias:**
```bash
uv run --with subliminal --with watchdog --with babelfish ./monitor-legendas.py
```

**Ver estatísticas:**
```bash
legendas-stats
# ou
uv run --with subliminal --with watchdog --with babelfish ./monitor-legendas.py --stats
```

**Resetar histórico:**
```bash
legendas-reset
# ou
uv run --with subliminal --with watchdog --with babelfish ./monitor-legendas.py --reset
```

**Forçar busca para arquivo específico:**
```bash
uv run --with subliminal --with watchdog --with babelfish ./monitor-legendas.py --force "One-Punch Man"
```

## 🎯 Como Funciona

1. **Escaneamento inicial**: Varre todos os vídeos na pasta e subpastas
2. **Verifica banco de dados**: Pula arquivos já processados recentemente
3. **Busca legendas**: Para vídeos sem legenda, busca no OpenSubtitles
4. **Registra no SQLite**: Armazena resultado (encontrado/não encontrado/erro)
5. **Monitoramento contínuo**: Fica observando novos arquivos
6. **Retry inteligente**: Tenta novamente após 7 dias se não encontrou

### Estados do Banco

- `found` ✅ - Legenda encontrada e baixada
- `not_found` ❌ - Nenhuma legenda disponível
- `error` ⚠️ - Erro durante a busca

## 🗂️ Estrutura de Arquivos

```
~/.cache/monitor-legendas/
└── legendas.db              # Banco SQLite com histórico

~/Videos/viu/               # Pasta monitorada (configurável)
├── Serie S01E01.mp4
├── Serie S01E01.pt-BR.srt  # Legenda baixada automaticamente
└── ...
```

## 📊 Exemplo de Output

```bash
$ monitor-legendas
======================================================================
🎬 Monitor de Legendas Automático
======================================================================
📂 Pasta monitorada: /home/levi/Videos/viu
🌐 Idioma: Português (Brasil)
🔌 Provider: OpenSubtitles
⏱️  Delay entre buscas: 3s
🔄 Retry automático: 7 dias
💾 Banco de dados: /home/levi/.cache/monitor-legendas/legendas.db
======================================================================

📋 FASE 1: Escaneamento Inicial
----------------------------------------------------------------------
📁 Escaneando pasta: /home/levi/Videos/viu
📊 Total de vídeos: 6
📊 Vídeos sem legenda: 3
📊 Vídeos com legenda: 3

[1/3] Processando...
🔍 Buscando legendas para: One-Punch Man S03E12.mp4
   Detectado: One-Punch Man - S03E12
✅ Legenda baixada: One-Punch Man S03E12.mp4
   Provider: opensubtitles
...

📊 Estatísticas: 5 encontradas | 1 não encontradas | 0 erros

👁️  FASE 2: Monitoramento em Tempo Real
----------------------------------------------------------------------
🟢 Monitoramento ativo - Aguardando novos vídeos...
💡 Dica: Copie vídeos para a pasta e as legendas serão baixadas automaticamente
⚠️  Pressione Ctrl+C para parar
```

## 🔧 Configuração

### Alterar pasta monitorada

Linha 37 do script:
```python
VIDEO_DIR = Path("/seu/caminho/aqui")
```

### Alterar delay entre buscas

Linha 40 do script:
```python
DELAY_BETWEEN_VIDEOS = 5  # segundos
```

### Alterar período de retry

Linha 41 do script:
```python
RETRY_AFTER_DAYS = 14  # dias
```

### Adicionar mais providers

⚠️ **Atenção**: Apenas OpenSubtitles está ativo por padrão devido a problemas de rate limiting em outros providers.

Se quiser experimentar outros, edite a linha 286:
```python
providers=['opensubtitles', 'podnapisi']  # adicionar com cuidado
```

## 🐛 Troubleshooting

### Nenhuma legenda encontrada

- Verifique se o nome do arquivo está no formato correto:
  - Séries: `Nome da Serie S01E01.mp4`
  - Filmes: `Nome do Filme (2024).mp4`
- Nem todos os episódios têm legendas disponíveis no OpenSubtitles
- Use `--force` para tentar novamente manualmente

### Script continua baixando a mesma legenda

- Isso foi corrigido! O script agora detecta legendas com sufixo de idioma (`.pt-BR.srt`)
- Se ainda acontecer, verifique se está usando a versão mais recente

### Rate limiting

- O script já tem delay de 3s entre buscas
- Se ainda ocorrer, aumente `DELAY_BETWEEN_VIDEOS`
- Evite usar múltiplos providers simultaneamente

### Legenda no idioma errado

- O script busca apenas PT-BR
- Verifique a linha 39: `LANGUAGE = Language('por', 'BR')`

## 📚 Documentação Completa

Veja [DOCS.md](DOCS.md) para documentação detalhada com:
- Exemplos de uso avançados
- Estrutura do banco de dados
- Detalhes técnicos
- Casos de uso

## 🤝 Contribuindo

Contribuições são bem-vindas! Sinta-se livre para:

1. Fork o projeto
2. Criar uma branch (`git checkout -b feature/MinhaFeature`)
3. Commit suas mudanças (`git commit -m 'Adiciona MinhaFeature'`)
4. Push para a branch (`git push origin feature/MinhaFeature`)
5. Abrir um Pull Request

## 📝 TODO

- [ ] Suporte a múltiplos idiomas
- [ ] Interface web para gerenciar banco de dados
- [ ] Configuração via arquivo YAML/TOML
- [ ] Docker container
- [ ] Integração com Plex/Jellyfin
- [ ] Auto-renomear arquivos para melhor detecção

## 📄 Licença

MIT License - veja [LICENSE](LICENSE) para detalhes.

## 👤 Autor

**Levi** - [@levyvix](https://github.com/levyvix)

## 🙏 Agradecimentos

- [subliminal](https://github.com/Diaoul/subliminal) - Biblioteca de busca de legendas
- [watchdog](https://github.com/gorakhargosh/watchdog) - Monitoramento de arquivos
- [OpenSubtitles](https://www.opensubtitles.org) - Provider de legendas

---

**⭐ Se este projeto foi útil, considere dar uma estrela!**
