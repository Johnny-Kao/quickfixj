package quickfix;

import java.io.IOException;
import java.sql.SQLException;
import javax.sql.DataSource;

import org.mockito.AdditionalAnswers;
import org.mockito.Mockito;

public class ResearchJdbcStoreTest extends JdbcStoreTest {
    public void testConnectionFailureIsNotReportedAsStored() throws Exception {
        DataSource source = Mockito.mock(DataSource.class,
                AdditionalAnswers.delegatesTo(getTestDataSource()));
        JdbcStore store = new JdbcStore(new SessionSettings(), getSessionID(), source);
        Mockito.doThrow(new SQLException("Connection unavailable")).when(source).getConnection();

        try {
            boolean stored = store.set(123, "test message");
            assertFalse("A failed store operation must not report success", stored);
        } catch (IOException expected) {
            // An IOException is also a valid way to report failure.
        }
    }
}
