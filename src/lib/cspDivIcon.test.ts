// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { htmlToFragment } from './cspDivIcon';

describe('htmlToFragment', () => {
  it('aplica los estilos por CSSOM sin dejar atributos auxiliares', () => {
    const host = document.createElement('div');
    host.append(htmlToFragment('<div style="width:22px;background:#0d9488">7<span style="position:absolute"></span></div>'));
    const outer = host.firstElementChild as HTMLElement;
    expect(outer.style.width).toBe('22px');
    expect(outer.textContent).toBe('7');
    expect((outer.firstElementChild as HTMLElement).style.position).toBe('absolute');
    expect(host.querySelector('[data-css]')).toBeNull();
  });

  it('no ejecuta scripts del HTML', () => {
    const host = document.createElement('div');
    host.append(htmlToFragment('<img src="x" onerror="window.__xss=1"><script>window.__xss=1</script>'));
    expect((window as unknown as { __xss?: number }).__xss).toBeUndefined();
  });
});
