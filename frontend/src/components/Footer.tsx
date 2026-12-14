export function Footer() {
  return (
    <footer className="mt-auto border-t border-hairline">
      <div className="mx-auto max-w-7xl px-5 py-4 text-xs text-ink-faint sm:px-8">
        Data from{' '}
        <a
          href="https://github.com/FronkonGames/steam-games-dataset"
          target="_blank"
          rel="noopener noreferrer"
          className="text-ink-muted transition-colors hover:text-ink"
        >
          FronkonGames/steam-games-dataset
        </a>{' '}
        (MIT) &amp;{' '}
        <a
          href="https://store.steampowered.com/"
          target="_blank"
          rel="noopener noreferrer"
          className="text-ink-muted transition-colors hover:text-ink"
        >
          Steam
        </a>
        . Cover art belongs to its respective publishers.
      </div>
    </footer>
  );
}
