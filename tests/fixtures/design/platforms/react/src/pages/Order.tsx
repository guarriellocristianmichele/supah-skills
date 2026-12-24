import { Badge } from '../components/Badge'
import { router } from '../router'

export function Component() {
  return <><Badge /><button onClick={() => router.navigate('/orders')}>All orders</button></>
}
