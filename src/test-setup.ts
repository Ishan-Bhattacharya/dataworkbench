class NoResize implements ResizeObserver {
  readonly observed = new Set<Element>();

  observe(target: Element): void {
    this.observed.add(target);
  }

  unobserve(target: Element): void {
    this.observed.delete(target);
  }

  disconnect(): void {
    this.observed.clear();
  }
}

globalThis.ResizeObserver = NoResize;

function ignoreCall(): void {
  return undefined;
}

Element.prototype.scrollIntoView = ignoreCall;
Element.prototype.setPointerCapture = ignoreCall;
