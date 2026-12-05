import unittest
from .test_users import CompanyOnboardingTestCase


def suite():
    test_suite = unittest.TestSuite()
    test_suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(CompanyOnboardingTestCase))
    return test_suite
