package quickfix;

import java.util.Properties;

import org.junit.Test;

import static org.junit.Assert.assertEquals;

public class ResearchSessionSettingsTest {
    @Test
    public void preservesPathInVariableValue() throws Exception {
        Properties values = new Properties();
        values.setProperty("test.path", "C:\\quickfix\\data");
        SessionSettings settings = new SessionSettings(values);
        settings.setString("FileStorePath", "${test.path}");
        assertEquals(values.getProperty("test.path"), settings.getString("FileStorePath"));
    }

    @Test
    public void preservesCurrencyNotationInVariableValue() throws Exception {
        Properties values = new Properties();
        values.setProperty("test.label", "USD $25");
        SessionSettings settings = new SessionSettings(values);
        settings.setString("Description", "${test.label}");
        assertEquals(values.getProperty("test.label"), settings.getString("Description"));
    }
}
