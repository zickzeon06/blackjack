const paths = {
  book: 'M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20',
  cards: 'M5 17 2 6 10 3 11 6 M9 6H21V22H9Z M15 10 18 14 15 18 12 14Z',
  history: 'M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5 M12 7v5l3 2',
  settings:
    'M10 2h4l.7 2.7 2 .9 2.5-1.2 2.6 3.5-1.8 2.3v3.6l1.8 2.3-2.6 3.5-2.5-1.2-2 .9L14 22h-4l-.7-2.7-2-.9-2.5 1.2-2.6-3.5L4 13.8v-3.6L2.2 8l2.6-3.6 2.5 1.2 2-.9Z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  arrow: 'M4 12h16 M13 5l7 7-7 7',
  back: 'M20 12H4m7-7-7 7 7 7',
  close: 'M5 5l14 14M19 5 5 19',
  plus: 'M5 12h14M12 5v14',
  stop: 'M5 6v12M10 6v12M15 6v12M20 6v12',
  log: 'M4 5h16M4 11h13M4 17h9',
  eye: 'M2 12Q12-3 22 12 12 27 2 12Z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  play: 'M7 4v16l13-8Z',
  download: 'M12 3v12m-5-5 5 5 5-5M3 16v5h18v-5',
  layers: 'M12 2 2 8l10 6 10-6zM2 12l10 6 10-6M2 16l10 6 10-6',
}
export type Icon = keyof typeof paths
export const icon = (name: Icon) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="' +
  paths[name] +
  '"/></svg>'
