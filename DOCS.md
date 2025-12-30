# Monitor de Legendas

Script que monitora automaticamente a pasta `/home/levi/Videos/viu` e baixa legendas em português para novos vídeos.

Usa **SQLite** para rastrear quais arquivos já foram processados, evitando buscas repetidas desnecessárias.

## Uso

```bash
# Iniciar monitoramento (usando alias)
monitor-legendas

# Ver estatísticas do banco de dados
monitor-legendas --stats

# Resetar histórico (tentar buscar tudo novamente)
monitor-legendas --reset

# Forçar nova busca para arquivo específico
monitor-legendas --force "One-Punch Man"

# Comando completo (sem alias)
uv run --with subliminal --with watchdog --with babelfish ~/.local/bin/monitor-legendas.py
```

## Como funciona

1. **Banco de dados SQLite**: Mantém histórico de todas as tentativas de busca
   - Localização: `~/.cache/monitor-legendas/legendas.db`
   - Registra: arquivo, data/hora, status, número de tentativas

2. **Escaneamento inicial**: Ao iniciar, escaneia todos os vídeos existentes na pasta e subpastas

3. **Busca inteligente**:
   - Pula arquivos que já têm legenda
   - Pula arquivos que já foram tentados recentemente
   - Tenta novamente automaticamente após 7 dias se não encontrou

4. **Download de legendas**: Para vídeos sem legenda, tenta baixar do OpenSubtitles

5. **Monitoramento em tempo real**: Fica observando a pasta e baixa legendas para novos vídeos automaticamente

6. **Salva no mesmo local**: A legenda é salva na mesma pasta do vídeo

7. **Rate limiting**: Aguarda 3 segundos entre cada busca para evitar bloqueios

## Dependências

- `subliminal`: Biblioteca para buscar legendas em múltiplos provedores
- `watchdog`: Monitoramento de sistema de arquivos
- `babelfish`: Suporte a idiomas

**Nota**: As dependências são instaladas automaticamente pelo UV quando você usa o alias ou comando acima.

## Providers de Legendas

Atualmente usa apenas **OpenSubtitles** (provider mais confiável e estável).

**Nota**: Outros providers foram removidos devido a:
- `podnapisi`: Rate limiting muito agressivo (429 errors)
- `legendastv`: Provider não disponível na versão atual do subliminal

## Formatos suportados

**Vídeos**: `.mkv`, `.mp4`, `.avi`, `.mov`, `.wmv`, `.flv`, `.webm`, `.m4v`
**Legendas**: `.srt`, `.sub`, `.ass`, `.ssa`, `.vtt`

## Logs

O script mostra logs detalhados:
- ✓ Legenda baixada com sucesso
- ✗ Nenhuma legenda encontrada
- ⚠ Pulando arquivo (legenda já existe)

## Banco de Dados SQLite

O script mantém um banco de dados local para rastrear tentativas de busca.

### Comandos do Banco

**Ver estatísticas:**
```bash
monitor-legendas --stats
```
Mostra:
- Total de arquivos processados
- Quantas legendas foram encontradas
- Quantas não foram encontradas
- Número de erros
- Data da última tentativa

**Resetar histórico:**
```bash
monitor-legendas --reset
```
Limpa todo o histórico. Útil quando:
- Quer tentar buscar tudo novamente
- Novos episódios foram adicionados aos sites de legenda

**Forçar busca para arquivo específico:**
```bash
monitor-legendas --force "Jujutsu"
```
Remove arquivo(s) do histórico (busca por nome parcial). Útil quando:
- Quer tentar novamente um arquivo específico
- Sabe que agora existe legenda para aquele episódio

### Retry Automático

Se uma legenda não foi encontrada, o script automaticamente tenta novamente após **7 dias**.

Isso é útil porque:
- Novos episódios podem não ter legenda imediatamente
- Legendas podem ser adicionadas aos sites posteriormente
- Evita poluir os logs com tentativas repetidas

## Parar o monitoramento

Pressione `Ctrl+C` no terminal onde o script está rodando.

## Melhorando a detecção de legendas

Para melhores resultados, nomeie seus arquivos seguindo o padrão:
- **Séries**: `Nome da Serie S01E01.mp4` ou `Nome da Serie - 1x01.mp4`
- **Filmes**: `Nome do Filme (Ano).mp4`

O script extrai automaticamente informações de série, temporada e episódio do nome do arquivo.

## Troubleshooting

**Nenhuma legenda encontrada?**
- Verifique se o nome do arquivo está correto
- Nem todos os episódios/filmes têm legendas em português no OpenSubtitles
- Tente renomear o arquivo seguindo o padrão acima
- Considere baixar manualmente de sites como [Legendas.tv](https://legendas.tv) ou [OpenSubtitles](https://www.opensubtitles.org)

**Erro de rate limiting?**
- O script já tem delay de 3 segundos entre buscas
- Se mesmo assim ocorrer, aumente o valor de `DELAY_BETWEEN_VIDEOS` no script

**Script pulando arquivos que você quer processar?**
- Use `monitor-legendas --force "nome_do_arquivo"` para forçar nova busca
- Ou use `monitor-legendas --reset` para resetar todo o histórico

## Exemplos de Uso

### Cenário 1: Primeira execução
```bash
$ monitor-legendas
# Escaneia todos os vídeos e tenta baixar legendas
# Registra tentativas no banco de dados
```

### Cenário 2: Verificar estatísticas
```bash
$ legendas-stats
📊 Estatísticas do Monitor de Legendas
=======================================
📈 Total de arquivos processados: 6
✅ Legendas encontradas: 2
❌ Legendas não encontradas: 3
⚠️  Erros durante busca: 1
🔄 Retry automático após: 7 dias
```

### Cenário 3: Forçar busca para série específica
```bash
$ monitor-legendas --force "Jujutsu"
♻️  Forçando nova busca para: Jujutsu
♻️  Removido do histórico: Episode 9 - Small Fry.mp4
♻️  Removido do histórico: Episode 10 - Idle Transfiguration.mp4

$ monitor-legendas
# Agora vai tentar buscar novamente para esses arquivos
```

### Cenário 4: Resetar tudo e tentar novamente
```bash
$ legendas-reset
🔄 Resetando histórico de tentativas...
✅ Histórico resetado! Todas as buscas serão feitas novamente.

$ monitor-legendas
# Tenta buscar legendas para TODOS os arquivos novamente
```

## Aliases Disponíveis

Após configurar o `.zshrc`, você tem acesso a:

- `monitor-legendas` - Inicia o monitoramento
- `legendas-stats` - Ver estatísticas do banco
- `legendas-reset` - Resetar histórico completo

## Informações Técnicas

### Banco de Dados
- **Tipo**: SQLite 3
- **Localização**: `~/.cache/monitor-legendas/legendas.db`
- **Tabela**: `subtitle_history`
- **Campos**: file_path, file_hash, status, last_attempt, attempt_count, subtitle_found, error_message, created_at

### Estados Possíveis
- `found` - Legenda encontrada e baixada
- `not_found` - Nenhuma legenda disponível
- `error` - Erro durante a busca

### Retry Logic
- Arquivos com status `not_found` são tentados novamente após 7 dias
- Arquivos com status `error` são tentados novamente após 7 dias
- Arquivos com status `found` não são reprocessados (a menos que a legenda seja removida)
