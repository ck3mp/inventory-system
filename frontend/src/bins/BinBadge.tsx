import { categoryProps } from '../categories'
import type { BinInfo } from '../model'
import s from './BinBadge.module.css'

/** A bin's code in its category's colours, as on its label in the drawer. */
export default function BinBadge({ info, size = 'medium' }: { info: BinInfo; size?: 'medium' | 'large' }) {
  return (
    <span className={s.badge} data-size={size} {...categoryProps(info.category)}>
      {info.code}
    </span>
  )
}
