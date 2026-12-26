# URV interactive browser demo

This is a self-contained, client-side demo with fictional records. It does not
run the desktop application, upload files, use accounts, call a server, or save
changes. Open `index.html` in a modern browser or serve this folder as static
files. Keep `index.html`, `styles.css`, `data.js`, and `app.js` together.

To embed on a website, host the folder on the same origin and use an iframe:

```html
<iframe
  src="/urv-demo/index.html"
  title="Interactive Universal Regulatory Viewer demo"
  style="width: 100%; height: 850px; border: 0"
></iframe>
```

Adjust the URL and height for the website. The demo has no download link because
the production download location and release approval have not been established.
Add a website-owned download link only when an approved artifact is available.

The interface follows the desktop's classic styling, dock layout, Chronology View
chronology, Viewer tabs, and Search and Record Details panels. It illustrates
the review workflow rather than reproducing every desktop feature. Only
Chronology View is implemented; folder selection, editing, exports and several
desktop toolbar actions are disabled. The library and Refresh operate on the
fictional in-memory workspace only. The tour enables the Display areas needed
for its steps. Relationships, dataset counts, documents, dates, paths and
labeling are invented; the dataset summary shows selected metadata rather than
parsing a real XPORT file. Planning dates are fictional targets, not agency
deadlines. Nothing is persisted between reloads.

## Manual checks

- Expand and collapse Navigator folders; open records from the tree.
- Review the dated Chronology View, select events, and follow Record Details
  relationships; toggle the Display checkboxes.
- Open the Application Library, refresh the mock workspace, and use the Viewer
  tabs, Bookmarks, and Actions menu.
- Search for `safety`, `manufacturing`, `adverse reactions`, and `meeting`;
  open a result and try a query with no results.
- Open updated labeling and use its section links; inspect the AE dataset summary.
- Start the guided review, use Back and Next through all seven steps, and close
  or finish it.
- Test the hosted iframe at desktop and narrow viewport widths with keyboard
  navigation. Confirm the fictional-data notice remains visible.
