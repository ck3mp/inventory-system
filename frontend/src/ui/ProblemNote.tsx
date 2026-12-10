import { describeProblem } from '../changes'
import Icon from '../Icon'
import s from './ProblemNote.module.css'

/** Why a change was refused, with the rules it would break. Nothing when there's no error. */
export default function ProblemNote({ error }: { error: unknown }) {
  if (!error) return null
  const { message, issues } = describeProblem(error)
  return (
    <div className={s.problem} role="alert">
      <Icon name="alert" size={18} />
      <div className={s.text}>
        <p>{message}</p>
        {issues.length > 0 && (
          <ul className={s.issues}>
            {issues.map((issue, i) => (
              <li key={i}>
                <b>{issue.code}</b>: {issue.message}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
