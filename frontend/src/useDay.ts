import { useOutletContext } from 'react-router-dom'
import { selectedDayId } from './api'

/** 取当前选中拍摄日：优先 Layout 通过 Outlet 传入的状态，回退 localStorage。 */
export function useDayId(): number | null {
  const ctx = useOutletContext<{ dayId: number | null } | undefined>()
  return ctx?.dayId ?? selectedDayId()
}
