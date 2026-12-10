window.GenealogyDates = {
  date(value) { return value ? value.split('-').reverse().join('.') : '?'; },
  part(person, prefix) {
    if (prefix === 'death' && person.isLiving === true) return '...';
    const value = person[prefix+'Date'];
    const note = person[prefix+'DateNote'];
    const text = this.date(value);
    return note ? `${text} (${note})` : text;
  },
  life(person) { return `${this.part(person,'birth')} – ${this.part(person,'death')}`; },
  /* Guest view (STORY-039, STORY-040): years only, never a day or a month. The year is `birthYear` / `deathYear`; the
     full date of the current guest snapshot gives the same year when the field is absent, so the card reads the same from
     that snapshot and from the reduced one (no birthDate / deathDate). `?` is an unknown year, the note of an approximate
     year stays, `...` is for a confirmed living person only and replaces the death year. */
  year(person, prefix) {
    const year = person[prefix+'Year'];
    if (Number.isInteger(year)) return year;
    const value = person[prefix+'Date'];
    return typeof value === 'string' && /^\d{4}(?!\d)/.test(value) ? Number(value.slice(0, 4)) : null;
  },
  yearPart(person, prefix) {
    if (prefix === 'death' && person.isLiving === true) return '...';
    const year = this.year(person, prefix);
    const text = year === null ? '?' : String(year);
    const note = person[prefix+'DateNote'];
    return note ? `${text} (${note})` : text;
  },
  /* The card line of the guest: a note of an approximate year is shown as the mark "~" before that year (the note itself, whatever
     its language, is in the tooltip and in the accessible name, which use lifeYears). */
  lifeYearsCompact(person) {
    const part = prefix => (person[prefix+'DateNote'] && !(prefix === 'death' && person.isLiving === true) ? '~' : '') + this.yearPart({...person, [prefix+'DateNote']: null}, prefix);
    return `${part('birth')} – ${part('death')}`;
  },
  lifeYears(person) { return `${this.yearPart(person,'birth')} – ${this.yearPart(person,'death')}`; }
};
