import { useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ArrowDown, ArrowUp, Plus, Trash2, Eye, EyeOff } from 'lucide-react'
import { emptyEntry, labels, sections } from './types'
import type { Candidate, Entry, Resume, Section } from './types'

export function Field({ label, value, onChange, multiline = false, placeholder = '', type = 'text' }: { label: string; value: string; onChange: (v: string) => void; multiline?: boolean; placeholder?: string; type?: string }) {
  return <label className="field"><span>{label}</span>{multiline ? <textarea value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder} rows={4} maxLength={20000} /> : <input type={type} value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder} maxLength={2000} />}</label>
}

export function CandidateEditor({ value, onChange }: { value: Candidate; onChange: (v: Candidate) => void }) {
  const set = (key: string, v: unknown) => onChange({ ...value, [key]: v })
  return <div className="candidate-editor">
    <section className="card"><h3>Основная информация</h3><p className="muted small">Контакты и профессиональный заголовок</p><div className="form-grid">
      <Field label="ФИО" value={value.name} onChange={v => set('name', v)} placeholder="Как к вам обращаться" />
      <Field label="Желаемая должность" value={value.headline} onChange={v => set('headline', v)} placeholder="Например, Python-разработчик" />
      <Field label="Электронная почта" type="email" value={value.email} onChange={v => set('email', v)} />
      <Field label="Телефон" type="tel" value={value.phone} onChange={v => set('phone', v)} />
      <Field label="Город" value={value.city} onChange={v => set('city', v)} />
    </div></section>
    <section className="card"><h3>О себе</h3><Field label="Профессиональное описание" value={value.summary} onChange={v => set('summary', v)} multiline placeholder="Специализация, сильные стороны, профессиональные интересы" /></section>
    {sections.filter((s): s is Exclude<Section, 'summary'> => s !== 'summary').map(section => <section className="card" key={section}>
      <div className="row between"><h3>{labels[section]}</h3><button className="button subtle small" onClick={() => set(section, [...value[section], emptyEntry()])}><Plus size={16} />Добавить</button></div>
      {!value[section].length && <p className="muted small">Добавьте сведения, которые хотите включить в резюме.</p>}
      {value[section].map((entry, index) => <EntryEditor key={entry.id} section={section} value={entry} onChange={v => set(section, value[section].map(e => e.id === entry.id ? v : e))} onDelete={() => set(section, value[section].filter(e => e.id !== entry.id))} onMove={delta => { const list = [...value[section]]; const next = index + delta; if (next >= 0 && next < list.length) { [list[index], list[next]] = [list[next], list[index]]; set(section, list) } }} first={index === 0} last={index === value[section].length - 1} />)}
    </section>)}
  </div>
}

function EntryEditor({ section, value, onChange, onDelete, onMove, first, last }: { section: Section; value: Entry; onChange: (v: Entry) => void; onDelete: () => void; onMove: (d: number) => void; first: boolean; last: boolean }) {
  const compact = ['skills', 'languages', 'links'].includes(section)
  const titles: Partial<Record<Section, string>> = { experience: 'Должность', education: 'Специальность / программа', skills: 'Навык', projects: 'Название проекта', achievements: 'Достижение / сертификат', languages: 'Язык', links: 'Название ссылки' }
  const set = (key: keyof Entry, v: string) => onChange({ ...value, [key]: v })
  return <div className="entry-edit"><div className="row between"><span className="eyebrow">{value.title || 'Новая запись'}</span><div className="row tight"><button className="icon-button" disabled={first} title="Переместить выше" onClick={() => onMove(-1)}><ArrowUp size={15}/></button><button className="icon-button" disabled={last} title="Переместить ниже" onClick={() => onMove(1)}><ArrowDown size={15}/></button><button className="icon-button danger" title="Удалить запись" onClick={onDelete}><Trash2 size={15}/></button></div></div>
    <div className="form-grid"><Field label={titles[section] || 'Название'} value={value.title} onChange={v => set('title', v)} />
      {!compact && <><Field label={section === 'education' ? 'Учебное заведение' : 'Организация'} value={value.organization} onChange={v => set('organization', v)} /><Field label="Начало / дата" value={value.start} onChange={v => set('start', v)} placeholder="09.2024" /><Field label="Окончание" value={value.end} onChange={v => set('end', v)} placeholder="По настоящее время" /></>}
    </div>
    <Field label={section === 'languages' ? 'Уровень владения' : 'Описание'} value={value.description} onChange={v => set('description', v)} multiline={!compact} />
    {['projects', 'links', 'achievements'].includes(section) && <Field label="Ссылка" value={value.url} onChange={v => set('url', v)} />}
  </div>
}

type Block = { key: string; kind: string; text: string }
function documentBlocks(resume: Resume): Block[] {
  const c = resume.content
  const blocks: Block[] = []
  const push = (kind: string, text: string) => { if (text) blocks.push({ key: String(blocks.length), kind, text }) }
  push('name', c.name || 'Ваше имя')
  push('headline', c.headline)
  push('contacts', [c.city, c.phone, c.email].filter(Boolean).join(' · '))
  for (const s of resume.order) {
    if (resume.hidden.includes(s) || !c[s].length) continue
    push('section', labels[s])
    if (s === 'summary') { for (const p of c.summary.split('\n')) push('body', p); continue }
    for (const entry of c[s]) {
      push('entry', [entry.title, entry.organization].filter(Boolean).join(' — '))
      push('meta', [entry.start, entry.end].filter(Boolean).join(' — '))
      for (const p of entry.description.split('\n')) push('body', p)
      push('body', entry.url)
    }
  }
  return blocks
}

export function Preview({ resume }: { resume: Resume }) {
  const measure = useRef<HTMLDivElement>(null)
  const [pages, setPages] = useState<Block[][]>([])
  const blocks = documentBlocks(resume)
  const signature = JSON.stringify(blocks)
  useLayoutEffect(() => {
    if (!measure.current) return
    const elements = [...measure.current.children] as HTMLElement[]
    const result: Block[][] = [[]]
    let height = 0
    elements.forEach((el, i) => {
      const h = el.getBoundingClientRect().height + 8
      const next = blocks[i].kind === 'section' ? (elements[i + 1]?.getBoundingClientRect().height || 0) + 8 : 0
      if (height + h + next > 970 && result[result.length - 1].length) { result.push([]); height = 0 }
      result[result.length - 1].push(blocks[i]); height += h
    })
    setPages(result)
  // Only document content changes affect pagination; parent controls scroll.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature])
  const render = (b: Block) => <div className={'doc-' + b.kind} key={b.key}>{b.text}</div>
  return <div className="preview-scroll"><div className="preview-measure document" ref={measure} aria-hidden="true">{blocks.map(render)}</div>{pages.map((page, i) => <div className="paper-wrap" key={i}><div className="paper document">{page.map(render)}</div><div className="page-caption">A4 · {i + 1} / {pages.length}</div></div>)}</div>
}

export function SectionOrder({ resume, onChange }: { resume: Resume; onChange: (v: Resume) => void }) {
  return <section className="card"><h3>Разделы документа</h3><p className="muted small">Измените порядок или скройте разделы. Данные сохранятся.</p>{resume.order.map((s, i) => <div className="order-item" key={s}><button className="icon-button" title={resume.hidden.includes(s) ? 'Показать раздел' : 'Скрыть раздел'} onClick={() => onChange({ ...resume, hidden: resume.hidden.includes(s) ? resume.hidden.filter(v => v !== s) : [...resume.hidden, s] })}>{resume.hidden.includes(s) ? <EyeOff size={16}/> : <Eye size={16}/>}</button><span className={resume.hidden.includes(s) ? 'muted' : ''}>{labels[s]}</span><button className="icon-button" disabled={!i} title="Выше" onClick={() => { const order = [...resume.order]; [order[i], order[i - 1]] = [order[i - 1], order[i]]; onChange({ ...resume, order }) }}><ArrowUp size={15}/></button><button className="icon-button" disabled={i === resume.order.length - 1} title="Ниже" onClick={() => { const order = [...resume.order]; [order[i], order[i + 1]] = [order[i + 1], order[i]]; onChange({ ...resume, order }) }}><ArrowDown size={15}/></button></div>)}</section>
}

export function Empty({ icon, title, text, action }: { icon: ReactNode; title: string; text: string; action?: ReactNode }) { return <div className="empty card"><div className="empty-icon">{icon}</div><h3>{title}</h3><p className="muted">{text}</p>{action}</div> }
