package example

import example.domain.Order
import example.infrastructure.Dispatch
import example.infrastructure.EmailLabel
import example.infrastructure.PrintLabel
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Test

class OrderTest {
    @Test
    fun quotesDispatch() {
        assertEquals(5, Order(3, 10).quote())
        assertEquals(9, Dispatch.fee(Order(4, 11)))
        assertEquals(94, Order(22, 91).quote())
        assertThrows(IllegalArgumentException::class.java) { Order(0, 1).quote() }
    }

    @Test
    fun rendersLabels() {
        assertEquals("[B-12] 1 unit at 5.03", PrintLabel().render(" b-12 ", 503, 1))
        assertEquals("[B-12] 2 units at 5.03", EmailLabel().render(" b-12 ", 503, 2))
    }
}
