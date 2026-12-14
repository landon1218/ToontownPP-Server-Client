"""Regression checks for the quiet-zone interest transition.

These checks deliberately inspect the transition source instead of importing a
running ShowBase.  The regression is about call ordering: the listener must be
installed before ``sendSetZoneMsg``, whose no-op path completes synchronously.
"""

import ast
import os
import unittest


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
MODULE_PATH = os.path.join(ROOT, 'toontown', 'hood', 'QuietZoneState.py')


def get_method(name):
    with open(MODULE_PATH, 'r', encoding='utf-8') as source_file:
        tree = ast.parse(source_file.read(), MODULE_PATH)

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == 'QuietZoneState':
            for child in node.body:
                if isinstance(child, ast.FunctionDef) and child.name == name:
                    return child
    raise AssertionError('Could not find QuietZoneState.%s' % name)


def calls_named(method, name):
    calls = []
    for node in ast.walk(method):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        if isinstance(function, ast.Attribute) and function.attr == name:
            calls.append(node)
    return calls


class QuietZoneInterestTests(unittest.TestCase):
    def test_listener_state_is_entered_before_interest_is_sent(self):
        method = get_method('enterWaitForSetZoneResponse')
        sends = calls_named(method, 'sendSetZoneMsg')
        requests = calls_named(method, 'request')

        self.assertEqual(len(sends), 1, 'each zone transition must send one interest request')
        complete_requests = [
            call for call in requests
            if call.args and isinstance(call.args[0], ast.Constant)
            and call.args[0].value == 'waitForSetZoneComplete'
        ]
        self.assertEqual(len(complete_requests), 1)
        self.assertLess(complete_requests[0].lineno, sends[0].lineno)

    def test_completion_state_listens_for_the_next_event(self):
        method = get_method('enterWaitForSetZoneComplete')
        self.assertEqual(len(calls_named(method, 'getNextSetZoneDoneEvent')), 1)
        self.assertEqual(len(calls_named(method, 'getLastSetZoneDoneEvent')), 0)


if __name__ == '__main__':
    unittest.main()
