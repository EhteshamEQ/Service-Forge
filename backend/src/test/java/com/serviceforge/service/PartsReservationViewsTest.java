package com.serviceforge.service;

import com.serviceforge.data.MockDataStore;
import com.serviceforge.dto.PartView;
import com.serviceforge.dto.ReservationView;
import com.serviceforge.model.Part;
import com.serviceforge.model.Reservation;
import com.serviceforge.model.ReservationStatus;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.lang.reflect.ParameterizedType;
import java.lang.reflect.Type;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** ADR required test: responses are built from immutable views; the service returns no live Part/Reservation. */
class PartsReservationViewsTest {

    private PartsReservationService service;

    @BeforeEach
    void setUp() {
        MockDataStore store = new MockDataStore();
        store.seed();
        service = new PartsReservationService(store);
    }

    @Test
    void publicServiceMethodsNeverDeclareLivePartOrReservationTypes() {
        for (Method m : PartsReservationService.class.getDeclaredMethods()) {
            if (!Modifier.isPublic(m.getModifiers())) {
                continue;
            }
            assertFalse(mentions(m.getGenericReturnType(), Part.class) || mentions(m.getGenericReturnType(), Reservation.class),
                    m.getName() + " must return views, not entities");
        }
    }

    private static boolean mentions(Type type, Class<?> target) {
        if (type == target) {
            return true;
        }
        if (type instanceof ParameterizedType p) {
            for (Type arg : p.getActualTypeArguments()) {
                if (mentions(arg, target)) {
                    return true;
                }
            }
        }
        return false;
    }

    @Test
    void returnedValuesAreImmutableViewRecordsAndListsAreUnmodifiable() {
        ReservationView reserved = service.reserve(1L, 2L, 3);
        PartView part = service.getPart(2L);
        assertTrue(ReservationView.class.isRecord());
        assertTrue(PartView.class.isRecord());
        assertEquals(ReservationView.class, reserved.getClass());
        assertEquals(PartView.class, part.getClass());

        List<PartView> parts = service.listParts();
        List<ReservationView> reservations = service.listReservationsForJob(1L);
        assertThrows(UnsupportedOperationException.class, () -> parts.add(part));
        assertThrows(UnsupportedOperationException.class, () -> parts.remove(0));
        assertThrows(UnsupportedOperationException.class, () -> reservations.add(reserved));
        assertThrows(UnsupportedOperationException.class, () -> reservations.clear());
    }

    @Test
    void earlierViewsAreSnapshotsAndAreNotMutatedByLaterChanges() {
        PartView partBefore = service.getPart(2L);
        ReservationView reserved = service.reserve(1L, 2L, 3);
        List<ReservationView> listBefore = service.listReservationsForJob(1L);
        assertEquals(25, partBefore.available(), "part view taken before the reserve keeps its old availability");

        ReservationView released = service.release(reserved.id());

        assertEquals(ReservationStatus.ACTIVE, reserved.status(), "view from reserve() is not mutated by release");
        assertEquals(ReservationStatus.ACTIVE, listBefore.get(0).status(), "list view is not mutated by release");
        assertEquals(ReservationStatus.RELEASED, released.status());
        assertEquals(25, service.getPart(2L).available());
    }
}
