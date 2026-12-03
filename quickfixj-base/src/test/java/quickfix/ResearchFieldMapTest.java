package quickfix;

import org.junit.Test;

import static org.junit.Assert.assertEquals;

public class ResearchFieldMapTest {
    @Test
    public void modifyingClonedGroupsDoesNotChangeOriginalGroupCount() throws Exception {
        Message original = new Message();
        Group first = new Group(73, 11);
        first.setString(11, "first");
        original.addGroup(first);

        Message copy = (Message) original.clone();
        Group second = new Group(73, 11);
        second.setString(11, "second");
        copy.addGroup(second);

        assertEquals(1, original.getGroupCount(73));
        assertEquals(1, original.getInt(73));
        assertEquals(2, copy.getGroupCount(73));
        assertEquals(2, copy.getInt(73));
    }
}
