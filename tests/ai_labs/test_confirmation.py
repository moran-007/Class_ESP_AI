"""Modal confirmation must not approve results changed by nested Tk callbacks."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch


class ConfirmationTests(unittest.TestCase):
    def test_context_change_while_confirming_rejects_old_plan(self):
        from ai_maker_labs.hardware_panel import HardwarePanel
        state = {'version':1, 'executed':False, 'invalidated':False}
        errors = []
        link = SimpleNamespace(
            prepare=lambda plan:plan,
            invalidate=lambda:state.update(invalidated=True),
            execute_prepared=lambda *args,**kwargs:state.update(executed=True),
        )
        panel = SimpleNamespace(
            link=link, window=None,
            plan=lambda:{'reply':'','actions':[{'action':'light','color':'blue'}]},
            context=lambda:state['version'],
            write=lambda value:None,
            error=lambda value:errors.append(str(value)),
            report=lambda value:None,
            start=lambda work,done:done(work()),
        )
        def confirm(*args,**kwargs):
            state['version'] = 2
            return True
        with patch('ai_maker_labs.hardware_panel.messagebox.askyesno',side_effect=confirm):
            HardwarePanel.prepare_action(panel)
        self.assertTrue(state['invalidated'])
        self.assertFalse(state['executed'])
        self.assertTrue(errors)


if __name__ == '__main__':
    unittest.main()
