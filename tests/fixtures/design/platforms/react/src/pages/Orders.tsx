import { Badge } from '../components/Badge'
import { OrderFilters } from '../components/OrderFilters'

export const Orders = ({ archived = false }) => <section hidden={archived}><OrderFilters /><Badge /></section>
