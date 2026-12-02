import { useMemo, useState } from 'react'
import { Check, Save, Sparkles, X } from 'lucide-react'
import { CandidateEditor, Field, Preview, SectionOrder } from './components'
import { labels } from './types'
import type { Candidate, Draft, Entry, Resume } from './types'
import { chooseSection, initialReview, proposedResume, reviewKeys, sectionChanged } from './review'
import type { ReviewChoice, ReviewKey } from './review'

const reviewLabels = { ...labels, headline: 'Профессиональный заголовок' }

export default function ReviewDialog({ review, original, busy, error, onClose, onSave }: {
  review: Draft; original: Resume; busy: boolean; error: string; onClose: () => void; onSave: (draft: Resume) => void
}) {
  const proposed = useMemo(() => proposedResume(review), [review])
  const [draft, setDraft] = useState(() => initialReview(review, original))
  const [choices, setChoices] = useState<Partial<Record<ReviewKey, ReviewChoice>>>({})
  const [reviewed, setReviewed] = useState(false)
  const changed = reviewKeys.filter(key => sectionChanged(original.content, proposed.content, key))
  const accepted = changed.filter(key => choices[key] === 'ai').length

  function choose(key: ReviewKey, choice: 'original' | 'ai') {
    setDraft(current => chooseSection(current, choice === 'ai' ? proposed : original, key))
    setChoices(current => ({ ...current, [key]: choice }))
    setReviewed(false)
  }
  function editContent(content: Candidate) {
    setChoices(current => {
      const next = { ...current }
      for (const key of reviewKeys) if (sectionChanged(draft.content, content, key)) next[key] = 'manual'
      return next
    })
    setDraft({ ...draft, content }); setReviewed(false)
  }

  return <div className="modal-backdrop"><section className="modal review-modal" role="dialog" aria-modal="true" aria-label="Согласование изменений ИИ">
    <div className="modal-heading"><div><h2>Выберите изменения по разделам</h2><p className="muted small">Сравните исходный текст с предложением ИИ. По умолчанию оставлены ваши разделы; каждый вариант можно принять, отменить или отредактировать.</p></div><button className="icon-button" title="Закрыть согласование" disabled={busy} onClick={onClose}><X/></button></div>
    {error && <div className="alert error" role="alert">{error}</div>}
    {!!review.warnings?.length && <details className="alert warning"><summary>На что обратить внимание при проверке ({review.warnings.length})</summary><p>Автопроверка сравнивает слова и числа и может ошибаться. Все предложения доступны для вашего решения.</p><ul>{review.warnings.map((warning, i) => <li key={i}>{warning}</li>)}</ul></details>}
    <div className="section-review-layout"><div className="section-review-list">
      <div className="card"><div className="row between"><h3>Согласование разделов</h3><span className="badge">Принято {accepted} из {changed.length}</span></div><p className="muted small">Справа — итоговая версия из выбранных разделов. Новое резюме сохранится после подтверждения.</p></div>
      {reviewKeys.map(key => {
        const hasChanges = changed.includes(key)
        const choice = choices[key] || 'original'
        return <section className="card section-choice" key={key} aria-label={reviewLabels[key]}>
          <div className="row between"><h3>{reviewLabels[key]}</h3><span className={'badge ' + (choice === 'ai' ? 'choice-ai' : '')}>{choice === 'manual' ? 'Отредактировано' : !hasChanges ? 'Без изменений' : choice === 'ai' ? 'Выбран ИИ' : 'Выбран исходный'}</span></div>
          {hasChanges ? <><div className="section-variants"><div className={'section-variant ' + (choice === 'original' ? 'selected' : '')}><span className="eyebrow">ИСХОДНЫЙ РАЗДЕЛ</span><SectionText value={original.content[key]}/></div><div className={'section-variant ' + (choice === 'ai' ? 'selected' : '')}><span className="eyebrow">ПРЕДЛОЖЕНИЕ ИИ</span><SectionText value={proposed.content[key]}/></div></div><div className="row wrap" role="group" aria-label={'Выбор: ' + reviewLabels[key]}><button className={'button ' + (choice === 'original' ? 'primary' : 'secondary')} disabled={busy} aria-pressed={choice === 'original'} onClick={() => choose(key, 'original')}><Check size={14}/>Оставить исходный</button><button className={'button ' + (choice === 'ai' ? 'primary' : 'secondary')} disabled={busy} aria-pressed={choice === 'ai'} onClick={() => choose(key, 'ai')}><Sparkles size={14}/>Принять вариант ИИ</button></div></> : <p className="muted small">{choice === 'manual' ? 'Раздел изменён вручную. Ваш текст отображается в итоговой версии.' : 'ИИ не предложил изменений в этом разделе. Сохранены исходные сведения.'}</p>}
        </section>
      })}
    </div><aside className="preview-panel review-preview"><div className="preview-toolbar"><span>Итоговая версия</span><span>A4 · выбранные разделы</span></div><Preview resume={draft}/></aside></div>
    <details className="card review-manual"><summary>Отредактировать итоговую версию вручную</summary><Field label="Название версии" value={draft.title} onChange={title => { setDraft({ ...draft, title }); setReviewed(false) }}/><SectionOrder resume={draft} onChange={value => { setDraft(value); setReviewed(false) }}/><CandidateEditor value={draft.content} onChange={editContent}/></details>
    <div className="modal-actions review-actions"><label className="checkbox"><input type="checkbox" checked={reviewed} disabled={busy} onChange={e => setReviewed(e.target.checked)}/>Я проверил(а) выбранные разделы и подтверждаю достоверность сведений</label><button className="button primary" disabled={busy || !reviewed} onClick={() => onSave(draft)}><Save size={17}/>Сохранить выбранную версию</button></div>
  </section></div>
}

function SectionText({ value }: { value: string | Entry[] }) {
  if (typeof value === 'string') return <p className="section-copy">{value || 'Раздел не заполнен'}</p>
  if (!value.length) return <p className="muted small">Раздел не заполнен</p>
  return <div className="section-entry-list">{value.map(entry => <div className="section-entry" key={entry.id}><h4>{[entry.title, entry.organization].filter(Boolean).join(' — ')}</h4>{(entry.start || entry.end) && <p className="muted small">{[entry.start, entry.end].filter(Boolean).join(' — ')}</p>}{entry.description && <p className="section-copy">{entry.description}</p>}{entry.url && <p className="source-text">{entry.url}</p>}</div>)}</div>
}
