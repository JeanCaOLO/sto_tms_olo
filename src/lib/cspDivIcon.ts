// divIcon de Leaflet compatible con la CSP sin 'unsafe-inline': Leaflet mete `html` con innerHTML y la CSP
// bloquea los atributos style de ese HTML. Aquí el HTML se parsea aparte (DOMParser, sin ejecutar nada) y los
// estilos se aplican por CSSOM (el.style.cssText), que la CSP no bloquea.
import L from 'leaflet';

export function htmlToFragment(html: string, doc: Document = document): DocumentFragment {
  const parsed = new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html');
  for (const el of parsed.body.querySelectorAll<HTMLElement>('[style]')) {
    el.dataset.css = el.getAttribute('style') ?? '';
    el.removeAttribute('style');
  }
  const fragment = doc.createDocumentFragment();
  for (const node of [...parsed.body.childNodes]) fragment.append(doc.importNode(node, true));
  for (const el of fragment.querySelectorAll<HTMLElement>('[data-css]')) {
    el.style.cssText = el.dataset.css ?? '';
    delete el.dataset.css;
  }
  return fragment;
}

export function cspDivIcon({ html, ...options }: Omit<L.DivIconOptions, 'html'> & { html: string }): L.DivIcon {
  const icon = L.divIcon({ ...options, html: '' });
  const base = icon.createIcon.bind(icon);
  icon.createIcon = (oldIcon?: HTMLElement) => {
    const div = base(oldIcon);
    div.replaceChildren(htmlToFragment(html, div.ownerDocument));
    return div;
  };
  return icon;
}
