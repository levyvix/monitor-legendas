#!/usr/bin/env python3
"""
Monitor de Legendas - Baixa legendas automaticamente para vídeos novos

Uso:
    uv run --with subliminal --with watchdog --with babelfish monitor-legendas.py

    # Resetar histórico (tentar buscar tudo novamente)
    uv run --with subliminal --with watchdog --with babelfish monitor-legendas.py --reset

    # Forçar busca para um arquivo específico
    uv run --with subliminal --with watchdog --with babelfish monitor-legendas.py --force "arquivo.mp4"

    # Ver estatísticas do banco
    uv run --with subliminal --with watchdog --with babelfish monitor-legendas.py --stats

Dependências:
    - subliminal: biblioteca para buscar legendas
    - watchdog: monitoramento de sistema de arquivos
    - babelfish: suporte a idiomas
"""

import os
import sys
import time
import sqlite3
import logging
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from subliminal import download_best_subtitles, region, save_subtitles, scan_video
from babelfish import Language

# Configuração
VIDEO_DIR = Path("/home/levi/Videos/viu")
VIDEO_EXTENSIONS = {'.mkv', '.mp4', '.avi', '.mov', '.wmv', '.flv', '.webm', '.m4v'}
LANGUAGE = Language('por', 'BR')  # Português do Brasil
DELAY_BETWEEN_VIDEOS = 3  # Segundos entre cada busca para evitar rate limiting
RETRY_AFTER_DAYS = 7  # Tentar novamente após 7 dias se não encontrou legenda
DB_PATH = Path.home() / '.cache' / 'monitor-legendas' / 'legendas.db'

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Desabilitar logs verbosos do subliminal
logging.getLogger('subliminal').setLevel(logging.WARNING)
logging.getLogger('enzyme').setLevel(logging.WARNING)

# Configurar cache do subliminal
region.configure('dogpile.cache.dbm',
                 arguments={'filename': '/tmp/subliminal.cache'})


# ============================================================================
# FUNÇÕES DE BANCO DE DADOS
# ============================================================================

def init_database():
    """Inicializa o banco de dados SQLite"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS subtitle_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_path TEXT UNIQUE NOT NULL,
            file_hash TEXT,
            status TEXT NOT NULL,
            last_attempt TIMESTAMP NOT NULL,
            attempt_count INTEGER DEFAULT 1,
            subtitle_found BOOLEAN DEFAULT 0,
            error_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    conn.commit()
    conn.close()


def get_file_hash(filepath):
    """Gera hash simples baseado em tamanho e modificação do arquivo"""
    try:
        stat = filepath.stat()
        return f"{stat.st_size}_{stat.st_mtime}"
    except Exception:
        return None


def should_try_download(video_path):
    """Verifica se devemos tentar baixar legenda para este arquivo"""
    # Primeiro verifica se já existe legenda
    if has_subtitle(video_path):
        return False

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    file_path_str = str(video_path)
    file_hash = get_file_hash(video_path)

    cursor.execute('''
        SELECT status, last_attempt, attempt_count, subtitle_found
        FROM subtitle_history
        WHERE file_path = ?
    ''', (file_path_str,))

    result = cursor.fetchone()
    conn.close()

    if not result:
        # Nunca tentamos buscar para este arquivo
        return True

    status, last_attempt, attempt_count, subtitle_found = result

    if subtitle_found:
        # Já encontramos legenda antes, verificar se ainda existe
        if has_subtitle(video_path):
            return False
        else:
            # Legenda foi removida, tentar novamente
            return True

    # Se não encontrou legenda, verificar se já passou tempo suficiente
    last_attempt_date = datetime.fromisoformat(last_attempt)
    days_since = (datetime.now() - last_attempt_date).days

    if days_since >= RETRY_AFTER_DAYS:
        logger.info(f"🔄 Tentando novamente ({days_since} dias desde última tentativa)")
        return True

    return False


def record_attempt(video_path, status, subtitle_found=False, error_message=None):
    """Registra tentativa de download no banco"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    file_path_str = str(video_path)
    file_hash = get_file_hash(video_path)

    cursor.execute('''
        INSERT INTO subtitle_history (file_path, file_hash, status, last_attempt, subtitle_found, error_message)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(file_path) DO UPDATE SET
            file_hash = excluded.file_hash,
            status = excluded.status,
            last_attempt = excluded.last_attempt,
            attempt_count = attempt_count + 1,
            subtitle_found = excluded.subtitle_found,
            error_message = excluded.error_message
    ''', (file_path_str, file_hash, status, datetime.now().isoformat(), subtitle_found, error_message))

    conn.commit()
    conn.close()


def get_statistics():
    """Retorna estatísticas do banco de dados"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    stats = {}

    # Total de arquivos processados
    cursor.execute('SELECT COUNT(*) FROM subtitle_history')
    stats['total_processed'] = cursor.fetchone()[0]

    # Legendas encontradas
    cursor.execute('SELECT COUNT(*) FROM subtitle_history WHERE subtitle_found = 1')
    stats['found'] = cursor.fetchone()[0]

    # Não encontradas
    cursor.execute('SELECT COUNT(*) FROM subtitle_history WHERE subtitle_found = 0 AND status = "not_found"')
    stats['not_found'] = cursor.fetchone()[0]

    # Erros
    cursor.execute('SELECT COUNT(*) FROM subtitle_history WHERE status = "error"')
    stats['errors'] = cursor.fetchone()[0]

    # Última tentativa
    cursor.execute('SELECT MAX(last_attempt) FROM subtitle_history')
    last = cursor.fetchone()[0]
    stats['last_attempt'] = last if last else 'Nunca'

    conn.close()
    return stats


def reset_database():
    """Limpa todo o histórico do banco"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM subtitle_history')
    conn.commit()
    conn.close()
    logger.info("🗑️  Histórico de tentativas resetado")


def force_retry(video_name):
    """Remove entrada do banco para forçar nova tentativa"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Buscar arquivo por nome parcial
    cursor.execute('''
        SELECT file_path FROM subtitle_history
        WHERE file_path LIKE ?
    ''', (f'%{video_name}%',))

    results = cursor.fetchall()

    if not results:
        logger.warning(f"❌ Nenhum arquivo encontrado com nome '{video_name}'")
        conn.close()
        return

    for (file_path,) in results:
        cursor.execute('DELETE FROM subtitle_history WHERE file_path = ?', (file_path,))
        logger.info(f"♻️  Removido do histórico: {Path(file_path).name}")

    conn.commit()
    conn.close()


def is_video_file(filepath):
    """Verifica se o arquivo é um vídeo suportado"""
    return Path(filepath).suffix.lower() in VIDEO_EXTENSIONS


def has_subtitle(video_path):
    """Verifica se já existe legenda para o vídeo"""
    video_path = Path(video_path)
    video_dir = video_path.parent
    video_stem = video_path.stem  # nome sem extensão

    subtitle_extensions = {'.srt', '.sub', '.ass', '.ssa', '.vtt'}

    # Procurar por arquivos que comecem com o nome do vídeo e terminem com extensão de legenda
    # Isso pega tanto "video.srt" quanto "video.pt-BR.srt"
    for subtitle_file in video_dir.glob(f"{video_stem}*"):
        if subtitle_file.suffix.lower() in subtitle_extensions:
            logger.info(f"Legenda já existe: {subtitle_file.name}")
            return True

    return False


def download_subtitle(video_path, force=False):
    """Baixa a melhor legenda disponível para o vídeo"""
    video_path = Path(video_path)

    if not video_path.exists():
        logger.warning(f"Arquivo não encontrado: {video_path}")
        return

    if has_subtitle(video_path):
        logger.info(f"⏭️  Pulando {video_path.name} - legenda já existe")
        record_attempt(video_path, 'found', subtitle_found=True)
        return

    # Verificar se devemos tentar baixar (a menos que seja forçado)
    if not force and not should_try_download(video_path):
        logger.info(f"⏭️  Pulando {video_path.name} - já tentado recentemente")
        return

    logger.info(f"🔍 Buscando legendas para: {video_path.name}")

    try:
        # Escanear o vídeo para extrair informações
        video = scan_video(str(video_path))
        logger.info(f"   Detectado: {video.series if hasattr(video, 'series') else video.title} - S{video.season:02d}E{video.episode:02d}" if hasattr(video, 'season') else f"   Detectado: {video.title}")

        # Buscar legendas - APENAS opensubtitles que é mais confiável
        # Removido 'podnapisi' e 'legendastv' por problemas de rate limiting e disponibilidade
        subtitles = download_best_subtitles(
            {video},
            {LANGUAGE},
            providers=['opensubtitles']
        )

        if subtitles and subtitles.get(video):
            # Salvar legendas
            save_subtitles(video, subtitles[video])
            subtitle_info = list(subtitles[video])[0]
            logger.info(f"✅ Legenda baixada: {video_path.name}")
            logger.info(f"   Provider: {subtitle_info.provider_name}")
            record_attempt(video_path, 'found', subtitle_found=True)
        else:
            logger.warning(f"❌ Nenhuma legenda encontrada: {video_path.name}")
            record_attempt(video_path, 'not_found', subtitle_found=False)

    except Exception as e:
        error_msg = str(e)
        logger.error(f"⚠️  Erro ao buscar legenda para {video_path.name}: {error_msg}")
        record_attempt(video_path, 'error', subtitle_found=False, error_message=error_msg)


class VideoHandler(FileSystemEventHandler):
    """Handler para eventos de sistema de arquivos"""

    def __init__(self):
        self.processing = set()

    def on_created(self, event):
        """Evento disparado quando arquivo é criado"""
        if event.is_directory:
            return

        filepath = event.src_path

        if not is_video_file(filepath):
            return

        # Evitar processar o mesmo arquivo múltiplas vezes
        if filepath in self.processing:
            return

        self.processing.add(filepath)

        # Aguardar um pouco para garantir que o arquivo foi completamente copiado
        logger.info(f"Novo vídeo detectado: {Path(filepath).name}")
        logger.info("Aguardando 5 segundos para garantir que a cópia terminou...")
        time.sleep(5)

        try:
            download_subtitle(filepath)
        finally:
            self.processing.discard(filepath)

    def on_moved(self, event):
        """Evento disparado quando arquivo é movido"""
        if event.is_directory:
            return

        filepath = event.dest_path

        if not is_video_file(filepath):
            return

        if filepath in self.processing:
            return

        self.processing.add(filepath)

        logger.info(f"Vídeo movido para pasta monitorada: {Path(filepath).name}")
        logger.info("Aguardando 2 segundos...")
        time.sleep(2)

        try:
            download_subtitle(filepath)
        finally:
            self.processing.discard(filepath)


def scan_existing_videos():
    """Escaneia vídeos existentes na pasta e baixa legendas faltantes"""
    logger.info(f"📁 Escaneando pasta: {VIDEO_DIR}")

    video_files = []
    for ext in VIDEO_EXTENSIONS:
        video_files.extend(VIDEO_DIR.rglob(f"*{ext}"))

    if not video_files:
        logger.info("ℹ️  Nenhum vídeo encontrado na pasta")
        return

    videos_sem_legenda = [v for v in video_files if not has_subtitle(v)]

    logger.info(f"📊 Total de vídeos: {len(video_files)}")
    logger.info(f"📊 Vídeos sem legenda: {len(videos_sem_legenda)}")
    logger.info(f"📊 Vídeos com legenda: {len(video_files) - len(videos_sem_legenda)}")

    if not videos_sem_legenda:
        logger.info("✅ Todos os vídeos já possuem legendas!")
        return

    logger.info("")
    for i, video_path in enumerate(videos_sem_legenda, 1):
        logger.info(f"[{i}/{len(videos_sem_legenda)}] Processando...")
        download_subtitle(video_path)
        if i < len(videos_sem_legenda):  # Não esperar após o último
            logger.info(f"⏳ Aguardando {DELAY_BETWEEN_VIDEOS}s para evitar rate limiting...")
            time.sleep(DELAY_BETWEEN_VIDEOS)


def print_statistics():
    """Exibe estatísticas do banco de dados"""
    stats = get_statistics()

    logger.info("=" * 70)
    logger.info("📊 Estatísticas do Monitor de Legendas")
    logger.info("=" * 70)
    logger.info(f"📂 Banco de dados: {DB_PATH}")
    logger.info(f"📁 Pasta monitorada: {VIDEO_DIR}")
    logger.info("")
    logger.info(f"📈 Total de arquivos processados: {stats['total_processed']}")
    logger.info(f"✅ Legendas encontradas: {stats['found']}")
    logger.info(f"❌ Legendas não encontradas: {stats['not_found']}")
    logger.info(f"⚠️  Erros durante busca: {stats['errors']}")
    logger.info(f"🕐 Última tentativa: {stats['last_attempt']}")
    logger.info("")
    logger.info(f"🔄 Retry automático após: {RETRY_AFTER_DAYS} dias")
    logger.info("=" * 70)


def main():
    """Função principal"""
    parser = argparse.ArgumentParser(
        description='Monitor de Legendas - Baixa legendas automaticamente para vídeos'
    )
    parser.add_argument('--reset', action='store_true',
                        help='Resetar histórico de tentativas (tentar buscar tudo novamente)')
    parser.add_argument('--force', type=str, metavar='ARQUIVO',
                        help='Forçar busca para arquivo específico (nome parcial)')
    parser.add_argument('--stats', action='store_true',
                        help='Mostrar estatísticas do banco de dados')

    args = parser.parse_args()

    # Inicializar banco de dados
    init_database()

    # Processar comandos especiais
    if args.stats:
        print_statistics()
        return

    if args.reset:
        logger.info("🔄 Resetando histórico de tentativas...")
        reset_database()
        logger.info("✅ Histórico resetado! Todas as buscas serão feitas novamente.")
        return

    if args.force:
        logger.info(f"♻️  Forçando nova busca para: {args.force}")
        force_retry(args.force)
        logger.info("✅ Arquivo(s) removido(s) do histórico. Execute novamente para buscar.")
        return

    # Modo normal: monitoramento
    if not VIDEO_DIR.exists():
        logger.error(f"❌ Pasta não encontrada: {VIDEO_DIR}")
        logger.info(f"📁 Criando pasta: {VIDEO_DIR}")
        VIDEO_DIR.mkdir(parents=True, exist_ok=True)

    logger.info("=" * 70)
    logger.info("🎬 Monitor de Legendas Automático")
    logger.info("=" * 70)
    logger.info(f"📂 Pasta monitorada: {VIDEO_DIR}")
    logger.info(f"🌐 Idioma: Português (Brasil)")
    logger.info(f"🔌 Provider: OpenSubtitles")
    logger.info(f"⏱️  Delay entre buscas: {DELAY_BETWEEN_VIDEOS}s")
    logger.info(f"🔄 Retry automático: {RETRY_AFTER_DAYS} dias")
    logger.info(f"💾 Banco de dados: {DB_PATH}")
    logger.info("=" * 70)
    logger.info("")

    # Escanear vídeos existentes primeiro
    logger.info("📋 FASE 1: Escaneamento Inicial")
    logger.info("-" * 70)
    scan_existing_videos()

    # Mostrar estatísticas
    logger.info("")
    stats = get_statistics()
    logger.info(f"📊 Estatísticas: {stats['found']} encontradas | {stats['not_found']} não encontradas | {stats['errors']} erros")

    # Iniciar monitoramento
    logger.info("")
    logger.info("👁️  FASE 2: Monitoramento em Tempo Real")
    logger.info("-" * 70)
    logger.info("🟢 Monitoramento ativo - Aguardando novos vídeos...")
    logger.info("💡 Dica: Copie vídeos para a pasta e as legendas serão baixadas automaticamente")
    logger.info("⚠️  Pressione Ctrl+C para parar")
    logger.info("")

    event_handler = VideoHandler()
    observer = Observer()
    observer.schedule(event_handler, str(VIDEO_DIR), recursive=True)
    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("")
        logger.info("🛑 Parando monitoramento...")
        observer.stop()

    observer.join()
    logger.info("✅ Monitor encerrado com sucesso")


if __name__ == "__main__":
    main()
