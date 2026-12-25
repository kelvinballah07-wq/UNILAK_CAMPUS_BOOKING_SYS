import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { Alert, Modal, Skeleton } from '../components/ui'
import { fmtDateTime } from '../format'

export default function ThesisDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [thesis, setThesis] = useState(null)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState(false)

  useEffect(() => {
    api.get(`/theses/${id}`).then(({ data }) => setThesis(data)).catch((err) => setError(errorMessage(err)))
  }, [id])

  const copyCitation = async () => {
    try {
      await navigator.clipboard.writeText(thesis.citation)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch { setError('Could not copy. Select the citation and copy it yourself.') }
  }

  const download = async () => {
    setBusy(true)
    try {
      const { data, headers } = await api.get(`/theses/${id}/download`, { responseType: 'blob' })
      const name = /filename="([^"]+)"/.exec(headers['content-disposition'] || '')?.[1] || 'thesis.pdf'
      const url = URL.createObjectURL(data)
      const a = Object.assign(document.createElement('a'), { href: url, download: name })
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      setError(err?.response?.status === 403 ? 'This thesis can only be read online.' : errorMessage(err))
    } finally { setBusy(false) }
  }

  const setAccess = async (allow) => {
    try {
      const { data } = await api.patch(`/theses/${id}`, { allow_download: allow })
      setThesis(data)
    } catch (err) { setError(errorMessage(err)) }
  }

  const remove = async () => {
    try {
      await api.delete(`/theses/${id}`)
      navigate('/theses', { replace: true })
    } catch (err) { setRemoving(false); setError(errorMessage(err)) }
  }

  const staff = thesis && thesis.final_mark !== undefined

  return (
    <>
      <Link to="/theses" className="back-link">Back to thesis library</Link>
      <Alert onClose={() => setError('')}>{error}</Alert>
      {!thesis ? (!error && <Skeleton rows={5} variant="detail" />) : (
        <div className="thesis-detail">
          <aside className="thesis-side">
            <div className="thesis-cover" aria-hidden="true">
              <span className="cover-uni">University of Lay Adventists of Kigali</span>
              <span className="cover-title">{thesis.title}</span>
              <span className="cover-author">{thesis.author_name}<br />{thesis.year}</span>
            </div>
            <Link to={`/theses/${id}/read`} className="btn btn-primary btn-block">Read online</Link>
            {(thesis.allow_download || staff) && (
              <button type="button" className="btn btn-ghost btn-block" onClick={download} disabled={busy}>
                {busy ? 'Preparing…' : 'Download PDF'}
              </button>
            )}
            <p className="muted small">
              {thesis.allow_download ? 'The author allows downloads.' : 'The author allows reading online only.'}
              {' '}{thesis.page_count} page{thesis.page_count === 1 ? '' : 's'}.
            </p>
          </aside>
          <article className="thesis-body">
            <h1>{thesis.title}</h1>
            <p className="muted">Final-year project by {thesis.author_name}</p>
            <dl className="thesis-meta">
              <div><dt>Department</dt><dd>{thesis.department}</dd></div>
              <div><dt>Year</dt><dd>{thesis.year}</dd></div>
              {thesis.supervisor && <div><dt>Supervisor</dt><dd>{thesis.supervisor}</dd></div>}
              {thesis.keywords.length > 0 && <div className="wide"><dt>Keywords</dt><dd>{thesis.keywords.join(', ')}</dd></div>}
            </dl>
            <h2>Abstract</h2>
            <p className="thesis-abstract">{thesis.abstract}</p>
            <section className="cite-box">
              <h2>Using this thesis in your work</h2>
              <p>Use it to learn and to find references. Write your own project in your own words, and cite this thesis when you use an idea from it.</p>
              <p className="citation">{thesis.author_name} ({thesis.year}). <em>{thesis.title}</em> [Final-year project, University of Lay Adventists of Kigali].</p>
              <button type="button" className="btn btn-ghost btn-small" onClick={copyCitation}>{copied ? 'Copied' : 'Copy citation'}</button>
            </section>
            {staff && (
              <section className="panel thesis-staff">
                <h2>Library record</h2>
                <dl className="thesis-meta">
                  <div><dt>Final mark</dt><dd>{thesis.final_mark} / 20</dd></div>
                  <div><dt>Opened</dt><dd>{thesis.views} time{thesis.views === 1 ? '' : 's'}</dd></div>
                  <div><dt>Downloaded</dt><dd>{thesis.downloads} time{thesis.downloads === 1 ? '' : 's'}</dd></div>
                  <div><dt>Added</dt><dd>{fmtDateTime(thesis.created_at)}{thesis.added_by ? ` by ${thesis.added_by}` : ''}</dd></div>
                </dl>
                <p className="muted small">Students never see the mark.</p>
                <div className="row-actions">
                  <button type="button" className="btn btn-ghost btn-small" onClick={() => setAccess(!thesis.allow_download)}>
                    {thesis.allow_download ? 'Change to read online only' : 'Allow downloads'}
                  </button>
                  <button type="button" className="btn btn-ghost btn-small btn-danger-text" onClick={() => setRemoving(true)}>Remove from library</button>
                </div>
              </section>
            )}
          </article>
        </div>
      )}
      {removing && (
        <Modal title="Remove this thesis?" onClose={() => setRemoving(false)}>
          <p><strong>{thesis.title}</strong> and its PDF will be deleted. Students will no longer find it.</p>
          <div className="modal-actions">
            <button className="btn btn-ghost" onClick={() => setRemoving(false)} autoFocus>Keep it</button>
            <button className="btn btn-danger" onClick={remove}>Remove thesis</button>
          </div>
        </Modal>
      )}
    </>
  )
}
