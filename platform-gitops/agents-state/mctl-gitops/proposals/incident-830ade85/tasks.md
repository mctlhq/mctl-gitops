# Tasks: incident-830ade85

1. [ ] Locate the definition of VMServiceScrape mctl-telegram-pa-server in the gitops repo.
2. [ ] Verify whether a matching pa-server Service and workload exist; if not, remove or gate the VMServiceScrape, otherwise fix the selector, namespaceSelector or port name.
3. [ ] Verify the change looks correct and touches only that scrape object.
