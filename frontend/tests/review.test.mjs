import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

// Test the same pure functions imported by the React review dialog.
const source = readFileSync(new URL('../src/review.ts', import.meta.url), 'utf8')
const compiled = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText
const { proposedResume, initialReview, chooseSection, sectionChanged } = await import('data:text/javascript;base64,' + Buffer.from(compiled).toString('base64'))

function fixture() {
  const entry = (id, title, description = '') => ({ id, title, description, organization: 'Source organization', start: '2024', end: '', url: '' })
  const original = { id: 'original', title: 'Original', content: { name: 'Candidate', email: '', phone: '', city: '', headline: 'Original headline', summary: 'Original summary', skills: [entry('s1', 'Python'), entry('s2', 'SQLite')], experience: [entry('e1', 'Developer', 'Original work description')], projects: [entry('p1', 'Planner', 'Original project description')], education: [], achievements: [], languages: [], links: [] }, order: ['summary', 'experience', 'projects', 'skills', 'education', 'achievements', 'languages', 'links'], hidden: [], source_resume_id: null, vacancy_id: null, updated_at: '' }
  const draft = structuredClone(original)
  draft.id = 'draft'; draft.source_resume_id = original.id
  draft.content.headline = 'AI headline'; draft.content.summary = 'AI summary'
  draft.content.skills.reverse()
  const review = { original, draft, warnings: ['Check terminology'], suggestion: { headline: 'AI headline', summary: 'AI summary', summary_evidence_ids: ['s1'], skill_ids: ['s2', 's1'], experience_ids: ['e1'], project_ids: ['p1'], wordings: [{ id: 'e1', text: 'Proposed work description' }, { id: 'p1', text: 'Proposed project description' }] } }
  return { original, review }
}

test('review starts with original content and new version metadata', () => {
  const { original, review } = fixture()
  const current = initialReview(review, original)
  assert.deepEqual(current.content, original.content)
  assert.equal(current.id, 'draft')
  assert.equal(current.source_resume_id, 'original')
  assert.deepEqual(review.draft.content.headline, 'AI headline')
})

test('AI descriptions are available without changing immutable facts', () => {
  const { original, review } = fixture()
  const proposed = proposedResume(review)
  assert.equal(proposed.content.experience[0].description, 'Proposed work description')
  assert.equal(proposed.content.experience[0].organization, original.content.experience[0].organization)
  assert.equal(proposed.content.experience[0].start, '2024')
  assert.equal(review.draft.content.experience[0].description, 'Original work description')
})

test('accept and revert independently by section; keep other choices and edits', () => {
  const { original, review } = fixture()
  const proposed = proposedResume(review)
  let current = initialReview(review, original)
  current = chooseSection(current, proposed, 'summary')
  current = chooseSection(current, proposed, 'experience')
  assert.equal(current.content.summary, 'AI summary')
  assert.equal(current.content.experience[0].description, 'Proposed work description')
  assert.equal(current.content.headline, 'Original headline')
  assert.deepEqual(current.content.skills, original.content.skills)
  current.content.projects[0].description = 'Manual edit'
  current = chooseSection(current, original, 'summary')
  assert.equal(current.content.summary, 'Original summary')
  assert.equal(current.content.experience[0].description, 'Proposed work description')
  assert.equal(current.content.projects[0].description, 'Manual edit')
  assert.equal(original.content.projects[0].description, 'Original project description')
})

test('skill ordering is accepted separately and can be restored', () => {
  const { original, review } = fixture()
  const proposed = proposedResume(review)
  let current = chooseSection(initialReview(review, original), proposed, 'skills')
  assert.deepEqual(current.content.skills.map(e => e.id), ['s2', 's1'])
  current = chooseSection(current, original, 'skills')
  assert.deepEqual(current.content.skills.map(e => e.id), ['s1', 's2'])
  assert.equal(sectionChanged(original.content, proposed.content, 'education'), false)
  assert.equal(sectionChanged(original.content, proposed.content, 'experience'), true)
})
