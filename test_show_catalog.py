import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault('TOGA_BACKEND', 'toga_textual')

import twittui_form
from twittui_form import TwitTUIForm
from twittui.shows import get_show_entry


class TestShowCatalog(unittest.TestCase):
    def setUp(self):
        self.form = TwitTUIForm('TestApp', 'org.twit.test')
        limiter = patch('twittui_form.api_rate_limiter.get', side_effect=lambda *args, **kwargs: twittui_form.requests.get(*args, **kwargs))
        limiter.start()
        self.addCleanup(limiter.stop)

    def test_hands_on_ai_uses_club_twit_feeds(self):
        entry = get_show_entry('Hands-On AI')
        self.assertIsNotNone(entry)
        self.assertEqual(entry.public_feeds, ('hoai_video_hd.xml', 'hoai.xml'))
        self.assertEqual(entry.memberful_feeds, (26749, 26748))

        with patch.dict(os.environ, {'twitcluburl': 'https://twit.memberfulcontent.com/rss/9999?auth=test'}), \
                patch.object(self.form, 'fetch_memberful_feed_items', return_value=[]) as fetch_feed:
            self.form.fetch_club_twit_rss_items('Hands-On AI', audio_only=False)
            self.assertEqual([call.args[0] for call in fetch_feed.call_args_list], [26749, 26748, 9999])

            fetch_feed.reset_mock()
            self.form.fetch_club_twit_rss_items('Hands-On AI', audio_only=True)
            self.assertEqual([call.args[0] for call in fetch_feed.call_args_list], [26748, 26749, 9999])

    @patch('twittui_form.requests.get')
    def test_public_api_catalog_does_not_require_credentials(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'shows': [{'label': 'Security Now', 'id': 1636}]}
        self.form._shows_cache = None

        with patch.object(self.form, 'get_api_app_id', return_value=''), \
                patch.object(self.form, 'get_api_app_key', return_value=''):
            self.assertIn('Security Now', self.form.fetch_shows())
        get.assert_called_once_with(
            'https://api.twit.tv/api/v1.0/shows?page=1&range=1000',
            headers={'Accept': 'application/json'},
            timeout=(10, 30),
        )

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_triangulation_in_api_catalog(self, get, _load):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'shows': [{'label': 'Security Now', 'id': 1636}]}
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertIn('Triangulation', self.form.fetch_shows())
            self.assertEqual(self.form.show_ids['Security Now'], 1636)

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_api_triangulation_keeps_its_id(self, get, _load):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'shows': [{'label': 'Triangulation', 'id': 42}]}
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertEqual(self.form.fetch_shows(), ['Triangulation'])
            self.assertEqual(self.form.show_ids['Triangulation'], 42)

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_api_catalog_requests_all_shows_once(self, get, _load):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'shows': [{'label': 'Zebra', 'id': 1}, {'label': 'Alpha', 'id': 2}, {'label': 'No ID'}]}
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertEqual(self.form.fetch_shows(), ['Alpha', 'No ID', 'Triangulation', 'Zebra'])
        self.assertEqual(self.form.show_ids['Alpha'], 2)
        self.assertIsNone(self.form.show_ids['No ID'])
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], 'https://api.twit.tv/api/v1.0/shows?page=1&range=1000')
        self.assertNotIn('app-id', get.call_args.kwargs['headers'])
        self.assertNotIn('app-key', get.call_args.kwargs['headers'])

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_show_catalog_sorts_ignoring_case(self, get, _load):
        shows = [('zebra', 1), ('Alpha', 2), ('beta', 3)]
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'shows': [{'label': name, 'id': sid} for name, sid in shows]}
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertEqual(self.form.fetch_shows(), ['Alpha', 'beta', 'Triangulation', 'zebra'])

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_api_catalog_preserves_show_active_flags(self, get, _load):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {
            'shows': [
                {'label': 'Active Show', 'id': 1, 'active': True},
                {'label': 'Ended Show', 'id': 2, 'active': False},
                {'label': 'Unknown Show', 'id': 3},
            ]
        }
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.form.fetch_shows()
        self.assertEqual(self.form.show_active, {'Active Show': True, 'Ended Show': False, 'Unknown Show': None, 'Triangulation': None})

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_api_catalog_extracts_created_showdate_and_active(self, get, _load):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {
            'shows': [
                {
                    'label': 'Security Now',
                    'id': 1636,
                    'created': '2005-08-18T22:06:55Z',
                    'showDate': 'New episodes every Tuesday.',
                    'active': True,
                },
                {
                    'label': 'Abby\'s Road',
                    'id': 1652,
                    'created': '2009-07-08T06:58:29Z',
                    'showDate': 'Although the show is no longer in production, you can enjoy episodes from the TWiT Archives.',
                    'active': False,
                },
            ]
        }
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            names = self.form.fetch_shows()
        self.assertIn('Security Now', names)
        self.assertEqual(self.form.show_active['Security Now'], True)
        self.assertEqual(self.form.show_active['Abby\'s Road'], False)
        self.assertEqual(self.form.show_date_bounds['Security Now'], ('2005-08-18T22:06:55Z', None))
        self.assertEqual(self.form.show_date_bounds['Abby\'s Road'], ('2009-07-08T06:58:29Z', None))
        self.assertEqual(self.form.show_date_bounds['Triangulation'], (None, None))
        self.assertEqual(self.form._show_date_cache['1636'], ('2005-08-18T22:06:55Z', None))

    def test_show_option_formats_fixed_width_metadata_before_name(self):
        self.form.show_active = {'Running': True, 'Finished': False}
        self.form.show_date_bounds = {
            'Running': ('2020-01-02', '2025-03-04'),
            'Finished': (None, None),
        }
        active = self.form._format_show_option('Running')
        ended = self.form._format_show_option('Finished')
        self.assertEqual(active[:10], '2020-01-02')
        self.assertEqual(active[13:23], '2025-03-04')
        self.assertEqual(active[25:32], 'Active ')
        self.assertTrue(active.endswith('Running'))
        self.assertEqual(ended[:10], 'Unknown   ')
        self.assertEqual(ended[13:23], 'Unknown   ')
        self.assertEqual(ended[25:32], 'Ended  ')
        self.assertTrue(ended.endswith('Finished'))

    @patch('twittui_form.requests.get')
    def test_show_date_bounds_single_page_archive(self, get):
        page = MagicMock(status_code=200)
        page.text = ('<a href="/shows/example/episodes/1"><span class="date">Jan 02 2010</span><br /></a>'
                     '<a href="/shows/example/episodes/2"><span class="date">Mar 04 2025</span><br /></a>')
        get.return_value = page
        self.assertEqual(self.form.fetch_show_date_bounds(123), ('2010-01-02', '2025-03-04'))
        get.assert_called_once()

    @patch('twittui_form.requests.get')
    def test_show_date_bounds_use_oldest_and_newest_archive_pages(self, get):
        oldest = MagicMock(status_code=200)
        oldest.text = ('<input class="page-number-input" max="2">'
                       '<a href="/shows/example/episodes/1"><span class="date">Jan 02 2010</span> - Oldest<br /></a>')
        newest = MagicMock(status_code=200)
        newest.text = ('<input class="page-number-input" max="2">'
                       '<a href="/shows/example/episodes/2"><span class="date">Mar 04 2025</span> - Newest<br /></a>')
        get.side_effect = [newest, oldest]
        self.assertEqual(self.form.fetch_show_date_bounds(123), ('2010-01-02', '2025-03-04'))
        self.assertEqual([call.kwargs['params']['page'] for call in get.call_args_list], [1, 2])

    @patch('twittui_form.requests.get')
    def test_show_date_bounds_are_unknown_without_id_or_archive(self, get):
        self.assertIsNone(self.form.fetch_show_date_bounds(None))
        get.assert_not_called()
        get.return_value.raise_for_status.side_effect = twittui_form.requests.RequestException('offline')
        self.assertIsNone(self.form.fetch_show_date_bounds(123))

    def test_display_selection_resolves_back_to_real_show_name(self):
        self.form.show_ids = {'Security Now': 1636}
        self.form.show_active = {'Security Now': True}
        self.form.show_date_bounds = {'Security Now': ('2010-01-01', '2025-01-01')}
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form._set_show_selector_items(['Security Now'], 'Security Now')
        self.assertNotEqual(self.form.show_combo.value, 'Security Now')
        self.assertEqual(self.form._selected_show_name(), 'Security Now')
        self.assertEqual(self.form.show_ids[self.form._selected_show_name()], 1636)

    def test_stale_show_date_refresh_does_not_update_catalog(self):
        self.form._catalog_request = 1
        self.form.show_ids = {'Show': 1}
        self.form.show_active = {'Show': True}
        self.form.show_date_bounds = {'Show': (None, None)}
        self.form.show_combo = SimpleNamespace(value='Show', items=[])
        worker = MagicMock()
        worker.fetch_show_date_bounds.return_value = ('2020-01-01', '2024-01-01')
        self.form._network_snapshot = MagicMock(return_value=worker)
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))
        self.form._refresh_show_dates(1, ['Show'])
        self.form._catalog_request = 2
        jobs[0][1](jobs[0][0]())
        self.assertEqual(self.form.show_date_bounds['Show'], (None, None))

    def test_refresh_show_dates_preserves_created_start_and_populates_scraped_end(self):
        self.form._catalog_request = 1
        self.form.show_ids = {'Security Now': 1636}
        self.form.show_active = {'Security Now': True}
        self.form.show_date_bounds = {'Security Now': ('2005-08-18T22:06:55Z', None)}
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        worker = MagicMock()
        worker.fetch_show_date_bounds.return_value = ('2005-08-19', '2025-03-04')
        self.form._network_snapshot = MagicMock(return_value=worker)
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))
        self.form._refresh_show_dates(1, ['Security Now'])
        jobs[0][1](jobs[0][0]())
        self.assertEqual(self.form.show_date_bounds['Security Now'], ('2005-08-18T22:06:55Z', '2025-03-04'))
        self.assertEqual(self.form._show_date_cache['1636'], ('2005-08-18T22:06:55Z', '2025-03-04'))

    def test_refresh_catalog_releases_wait_and_splash_after_episodes_while_dates_scrape_in_background(self):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form.show_active = {'Security Now': True}
        self.form.show_date_bounds = {'Security Now': ('2005-08-18', None)}
        self.form._set_rate_limit_wait = MagicMock()
        self.form.close_splash_screen = MagicMock()
        self.form.update_episodes_display = MagicMock()

        worker = MagicMock()
        worker.show_ids = {'Security Now': 1636}
        worker.show_active = {'Security Now': True}
        worker.show_date_bounds = {'Security Now': ('2005-08-18', None)}
        worker._show_date_cache = {}
        worker.fetch_shows.return_value = ['Security Now']
        worker.fetch_show_date_bounds.return_value = ('2005-08-18', '2025-03-04')
        worker.fetch_episodes.return_value = [{'title': 'SN 1'}]
        worker._episodes_all_loaded = True
        self.form._network_snapshot = MagicMock(return_value=worker)

        network_jobs = []
        self.form._run_network = lambda work, done: network_jobs.append((work, done))

        self.form._refresh_catalog()
        self.form._set_rate_limit_wait.assert_called_with(True)
        self.form._set_rate_limit_wait.reset_mock()

        # 1. Shows API finishes -> initial episodes + background date scraping both start
        network_jobs[0][1](['Security Now'])

        # Splash & wait dialog remain held while initial episodes are loading
        self.form._set_rate_limit_wait.assert_not_called()
        self.form.close_splash_screen.assert_not_called()

        episodes_job, dates_job = network_jobs[1:3]

        # 2. Initial episodes finish -> splash & wait dialog dismiss immediately without waiting for dates
        episodes_job[1](episodes_job[0]())
        self.form.close_splash_screen.assert_called_once()
        self.form._set_rate_limit_wait.assert_called_once_with(False)

        # 3. Background show-date scrape finishes later and updates bounds silently
        dates_job[1](('2005-08-18', '2025-03-04'))
        self.assertEqual(self.form.show_date_bounds['Security Now'], ('2005-08-18', '2025-03-04'))
        self.form.close_splash_screen.assert_called_once()
        self.form._set_rate_limit_wait.assert_called_once_with(False)

    def test_refresh_catalog_holds_wait_dialog_when_dates_finish_before_episodes(self):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form.show_active = {'Security Now': True}
        self.form.show_date_bounds = {'Security Now': ('2005-08-18', None)}
        self.form._set_rate_limit_wait = MagicMock()
        self.form.close_splash_screen = MagicMock()
        self.form.update_episodes_display = MagicMock()

        worker = MagicMock()
        worker.show_ids = {'Security Now': 1636}
        worker.show_active = {'Security Now': True}
        worker.show_date_bounds = {'Security Now': ('2005-08-18', None)}
        worker._show_date_cache = {}
        worker.fetch_shows.return_value = ['Security Now']
        worker.fetch_show_date_bounds.return_value = ('2005-08-18', '2025-03-04')
        worker.fetch_episodes.return_value = [{'title': 'SN 1'}]
        worker._episodes_all_loaded = True
        self.form._network_snapshot = MagicMock(return_value=worker)

        network_jobs = []
        self.form._run_network = lambda work, done: network_jobs.append((work, done))

        self.form._refresh_catalog()
        self.form._set_rate_limit_wait.assert_called_with(True)
        self.form._set_rate_limit_wait.reset_mock()

        # Shows API finishes
        network_jobs[0][1](['Security Now'])

        episodes_job, dates_job = network_jobs[1:3]

        # Dates finish first -> wait dialog and splash remain open until initial episodes complete
        dates_job[1](('2005-08-18', '2025-03-04'))
        self.form._set_rate_limit_wait.assert_not_called()
        self.form.close_splash_screen.assert_not_called()

        # Episodes finish second -> splash & wait dialog dismiss once
        episodes_job[1](episodes_job[0]())
        self.form.close_splash_screen.assert_called_once()
        self.form._set_rate_limit_wait.assert_called_once_with(False)

    @patch('twittui_form.load_twittui_dotenv')
    def test_deferred_first_episode_page_does_not_reconcile_entire_partial_cache(self, _load):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form._episodes_cache = {'1636': [{'id': 'cached-old', 'title': 'Cached episode'}]}
        self.form._episodes_all_loaded = False
        self.form._defer_episodes_persist = True

        def response_for_page(page):
            start = 151 - (page - 1) * 50
            episodes = [
                {'id': str(ep_id), 'label': f'Episode {ep_id}'}
                for ep_id in range(start, start - 50, -1)
            ]
            next_link = f'https://api.twit.tv/api/v1.0/episodes?page={page + 1}' if page < 3 else None
            return SimpleNamespace(
                status_code=200,
                json=lambda: {'count': 150, 'episodes': episodes, '_links': {'next': next_link}},
            )

        with patch.object(self.form, 'get_api_app_id', return_value='id'), \
             patch.object(self.form, 'get_api_app_key', return_value='key'), \
             patch('twittui_form.api_rate_limiter.get', side_effect=lambda url, **kwargs: response_for_page(
                 int(url.split('page=')[1].split('&')[0])
             )) as get:
            episodes = self.form.fetch_episodes(1636, page=1)

        self.assertEqual(get.call_count, 1)
        self.assertEqual(len(episodes), 50)

    @patch('twittui_form.load_twittui_dotenv')
    def test_incomplete_background_backfill_preserves_existing_episode_cache(self, _load):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        cached_episode = {'id': 'cached-old', 'title': 'Cached episode'}
        self.form._episodes_cache = {'1636': [cached_episode]}
        self.form._episodes_all_loaded = False
        self.form._save_to_persistent_cache = MagicMock()
        self.form._set_rate_limit_wait = MagicMock()
        self.form.update_episodes_display = MagicMock()
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))

        page_one = SimpleNamespace(
            status_code=200,
            json=lambda: {
                'count': 100,
                'episodes': [{'id': str(i), 'label': f'Episode {i}'} for i in range(50)],
                '_links': {'next': 'https://api.twit.tv/api/v1.0/episodes?page=2'},
            },
        )
        page_two = SimpleNamespace(status_code=503, json=lambda: {})
        self.form.on_all_press(None)

        with patch.object(self.form, 'get_api_app_id', return_value='id'), \
             patch.object(self.form, 'get_api_app_key', return_value='key'), \
             patch('twittui_form.api_rate_limiter.get', side_effect=[page_one, page_two]):
            page_one_result = jobs[0][0]()
            jobs[0][1](page_one_result)
            backfill_result = jobs[1][0]()
            jobs[1][1](backfill_result)

        self.assertEqual(self.form._episodes_cache, {'1636': [cached_episode]})
        self.form._save_to_persistent_cache.assert_not_called()

    @patch('twittui_form.load_twittui_dotenv')
    def test_clear_cache_invalidates_active_episode_backfill(self, _load):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form._episodes_cache = {'1636': [{'id': 'cached-old', 'title': 'Cached episode'}]}
        self.form._episodes_all_loaded = False
        self.form._save_to_persistent_cache = MagicMock()
        self.form._delete_from_persistent_cache = MagicMock()
        self.form._set_rate_limit_wait = MagicMock()
        self.form.update_episodes_display = MagicMock()
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))

        page_one = SimpleNamespace(
            status_code=200,
            json=lambda: {
                'count': 100,
                'episodes': [{'id': str(i), 'label': f'Episode {i}'} for i in range(50)],
                '_links': {'next': 'https://api.twit.tv/api/v1.0/episodes?page=2'},
            },
        )
        page_two = SimpleNamespace(
            status_code=200,
            json=lambda: {
                'count': 100,
                'episodes': [{'id': str(i), 'label': f'Episode {i}'} for i in range(50, 100)],
                '_links': {},
            },
        )
        self.form.on_all_press(None)

        with patch.object(self.form, 'get_api_app_id', return_value='id'), \
             patch.object(self.form, 'get_api_app_key', return_value='key'), \
             patch('twittui_form.api_rate_limiter.get', side_effect=[page_one, page_two]):
            page_one_result = jobs[0][0]()
            jobs[0][1](page_one_result)
            self.form.clear_cache()
            backfill_result = jobs[1][0]()
            jobs[1][1](backfill_result)

        self.assertEqual(len(self.form._episodes_cache), 0)
        self.assertFalse(self.form._episodes_backfilling)
        self.form._save_to_persistent_cache.assert_not_called()
        self.form._delete_from_persistent_cache.assert_called_once_with()

    def test_show_list_display_and_selection_survive_date_refresh(self):
        import asyncio
        import toga
        import toga.platform
        from textual.app import App, ComposeResult
        from toga_textual_backend import patch_toga_textual

        os.environ['TOGA_BACKEND'] = 'toga_textual'
        toga.platform.get_backend.cache_clear()
        toga.platform.get_factory.cache_clear()
        patch_toga_textual()

        self.form.show_ids = {'Alpha': 1, 'A Much Longer Name': 2, 'Zulu': 3}
        self.form.show_active = {'Alpha': True, 'A Much Longer Name': False}
        self.form.show_date_bounds = {
            'Alpha': ('2020-01-02', '2025-03-04'),
            'A Much Longer Name': (None, None),
            'Zulu': ('2018-05-06', '2024-07-08'),
        }
        shows = sorted(self.form.show_ids, key=str.casefold)
        self.form.show_combo = toga.Selection(items=[])
        self.form._set_show_selector_items(shows, 'Zulu')
        selection = self.form.show_combo

        class ShowListApp(App):
            def compose(self) -> ComposeResult:
                yield selection._impl.native

        async def run_show_list_test():
            async with ShowListApp().run_test() as pilot:
                labels = [title for title, _ in selection._impl._options]
                self.assertEqual(labels, [self.form._format_show_option(name) for name in shows])
                self.assertTrue(all(label.endswith(name) for label, name in zip(labels, shows)))
                self.assertTrue(all(label[10:13] == ' - ' for label in labels))
                self.assertTrue(all(label[23:25] == '  ' for label in labels))
                self.assertTrue(all(label[32:34] == '  ' for label in labels))

                by_name = dict(zip(shows, labels))
                self.assertEqual(by_name['Alpha'][25:32], 'Active ')
                self.assertEqual(by_name['A Much Longer Name'][:10], 'Unknown   ')
                self.assertEqual(by_name['A Much Longer Name'][13:23], 'Unknown   ')
                self.assertEqual(by_name['A Much Longer Name'][25:32], 'Ended  ')
                self.assertEqual(by_name['Zulu'][25:32], 'Unknown')

                selection._impl.native.value = str(shows.index('A Much Longer Name'))
                await pilot.pause()
                self.assertEqual(self.form._selected_show_name(), 'A Much Longer Name')

                self.form.show_date_bounds['A Much Longer Name'] = ('2012-03-04', '2023-04-05')
                selected_show = self.form._selected_show_name()
                self.form._set_show_selector_items(shows, selected_show)
                await pilot.pause()

                updated_labels = [title for title, _ in selection._impl._options]
                updated_by_name = dict(zip(shows, updated_labels))
                self.assertEqual(updated_by_name['A Much Longer Name'][:10], '2012-03-04')
                self.assertEqual(updated_by_name['A Much Longer Name'][13:23], '2023-04-05')
                self.assertEqual(self.form._selected_show_name(), 'A Much Longer Name')
                self.assertEqual(self.form.show_ids[self.form._selected_show_name()], 2)

        asyncio.run(run_show_list_test())


    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_catalog_loads_all_pages(self, get, _load):
        for page_count in (1, 2, 4, 6):
            with self.subTest(page_count=page_count):
                get.reset_mock()
                self.form.clear_cache()
                pages = []
                for page_number in range(1, page_count + 1):
                    shows = [{'label': f'Show {page_number}', 'id': page_number}]
                    links = {'next': {'href': f'https://api.twit.tv/api/v1.0/shows/?page={page_number + 1}'}} if page_number < page_count else {}
                    pages.append({'shows': shows, '_links': links})
                responses = [MagicMock(status_code=200) for _ in pages]
                for response, page in zip(responses, pages):
                    response.json.return_value = page
                get.side_effect = responses
                with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
                    names = self.form.fetch_shows()
                for page in pages:
                    for show in page['shows']:
                        self.assertIn(show['label'], names)
                        self.assertEqual(self.form.show_ids[show['label']], show['id'])
                self.assertEqual(get.call_count, page_count)

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_invalid_or_repeated_next_link_uses_fallback(self, get, _load):
        self.form.api_status_label = MagicMock()
        for href in (
            'https://evil.example/shows?page=2',
            'https://twit.tv/api/v1.0/shows',
            'https://api.twit.tv.evil.example/api/v1.0/shows?page=2',
            '?page=1',
        ):
            with self.subTest(href=href):
                get.reset_mock()
                get.return_value.status_code = 200
                get.return_value.json.return_value = {'shows': [{'label': 'Partial', 'id': 1}], '_links': {'next': {'href': href}}}
                with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
                    self.assertNotIn('Partial', self.form.fetch_shows())
                get.assert_called_once()
                self.assertIn('fallback', self.form.api_status_label.text.lower())

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_later_catalog_page_failure_uses_fallback(self, get, _load):
        self.form.api_status_label = MagicMock()
        first, second = MagicMock(status_code=200), MagicMock(status_code=503)
        first.json.return_value = {'shows': [{'label': 'Partial', 'id': 1}], '_links': {'next': {'href': '?page=2'}}}
        get.side_effect = [first, second]
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertNotIn('Partial', self.form.fetch_shows())
        self.assertEqual(get.call_count, 2)
        self.assertIn('503', self.form.api_status_label.text)

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_episode_catalog_requests_bounded_page(self, get, _load):
        self.form.show_combo = MagicMock(value='Test')
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'episodes': [{'label': 'First'}, {'label': 'Second'}]}
        with patch.object(self.form, 'get_api_app_id', return_value=''), patch.object(self.form, 'get_api_app_key', return_value=''):
            episodes = self.form.fetch_episodes(123, sort='-airingDate')
            self.assertEqual([e['title'] for e in episodes], ['First', 'Second'])
            self.assertEqual(self.form.fetch_episodes(123, page=2), [])
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs['headers'], {'Accept': 'application/json'})
        self.assertIn('page=1&range=50', get.call_args.args[0])
        self.assertIn('sort=-airingDate', get.call_args.args[0])

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_episode_next_page_is_loaded_on_demand(self, get, _load):
        self.form.show_combo = MagicMock(value='Test')
        first, second = MagicMock(status_code=200), MagicMock(status_code=200)
        first.json.return_value = {'episodes': [{'label': 'First'}], '_links': {'next': {'href': '?page=2'}}}
        second.json.return_value = {'episodes': [{'label': 'Second'}]}
        get.side_effect = [first, second]
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertEqual(self.form.fetch_episodes(123)[0]['title'], 'First')
            self.assertFalse(self.form._episodes_all_loaded)
            self.assertEqual(self.form.fetch_episodes(123, page=2)[0]['title'], 'Second')
            self.assertEqual(self.form.fetch_episodes(123, page=3), [])
        self.assertEqual(get.call_count, 2)
        self.assertIn('page=2', get.call_args.args[0])

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_api_failure_loads_all_available_rss_items_and_warns(self, get, _load):
        self.form.show_combo = MagicMock(value='Security Now')
        get.return_value.status_code = 500
        items = [{'title': f'Episode {i}'} for i in range(50)]
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'), patch.object(self.form, 'fetch_show_rss_items', return_value=items):
            episodes = self.form.fetch_episodes(1636)
            self.assertEqual(len(episodes), 50)
            self.assertEqual(self.form.fetch_episodes(1636, page=2), [])
        self.assertIn('500', self.form._episode_api_status)
        get.assert_called_once()

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_episode_count_detects_additional_pages_without_next_link(self, get, _load):
        self.form.show_combo = MagicMock(value='Security Now')
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'count': 2500, 'episodes': [{'label': 'Partial'}]}
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertEqual(self.form.fetch_episodes(1636)[0]['title'], 'Partial')
        self.assertFalse(self.form._episodes_all_loaded)
        get.assert_called_once()

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_later_episode_page_failure_preserves_api_source(self, get, _load):
        self.form.show_combo = MagicMock(value='Test')
        first, second = MagicMock(status_code=200), MagicMock(status_code=500)
        first.json.return_value = {'episodes': [{'label': 'First'}], '_links': {'next': {'href': '?page=2'}}}
        get.side_effect = [first, second]
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'), patch.object(self.form, 'fetch_show_rss_items') as rss:
            self.form.fetch_episodes(123)
            self.assertEqual(self.form.fetch_episodes(123, page=2), [])
        rss.assert_not_called()
        self.assertIn('500', self.form._episode_api_status)

    def test_next_page_failure_is_displayed_without_losing_episodes(self):
        self.form.show_combo = MagicMock(value='Test')
        self.form.show_ids = {'Test': 123}
        self.form.current_page = 1
        self.form.current_episodes = [{'title': 'First'}]
        self.form.api_status_label = MagicMock(text='')
        worker = MagicMock()
        worker._episodes_all_loaded = False
        worker._episode_api_status = 'Episodes API failed (HTTP 500)'
        worker.fetch_episodes.return_value = []
        with patch.object(self.form, '_network_snapshot', return_value=worker), patch.object(self.form, '_run_network', side_effect=lambda work, done: done(work())):
            self.form.on_next_press(None)
        self.assertEqual(self.form.current_page, 1)
        self.assertEqual(self.form.current_episodes, [{'title': 'First'}])
        self.assertIn('500', self.form.api_status_label.text)

    def test_episode_source_propagates_from_worker(self):
        self.form.show_combo = MagicMock(value='Test')
        self.form.show_ids = {'Test': 123}
        worker = MagicMock()
        worker.fetch_episodes.side_effect = lambda *args, **kwargs: [{'title': 'First'}]
        worker._episodes_from_api = True
        worker._triangulation_rss_fallback = False
        with patch.object(self.form, '_network_snapshot', return_value=worker), patch.object(self.form, '_run_network', side_effect=lambda work, done: done(work())), patch.object(self.form, 'update_episodes_display'):
            self.form.load_episodes_for_selected_show()
        self.assertTrue(self.form._episodes_from_api)

    def test_selected_show_loads_all_pages(self):
        self.form.show_combo = MagicMock(value='Test')
        self.form.show_ids = {'Test': 123}
        self.form.search_input = MagicMock(value='')
        worker = MagicMock()
        worker._episodes_all_loaded = False
        def fetch(show_id, page):
            worker._episodes_all_loaded = page == 3
            return [{'title': f'Episode {page}'}]
        worker.fetch_episodes.side_effect = fetch
        with patch.object(self.form, '_network_snapshot', return_value=worker), patch.object(self.form, '_run_network', side_effect=lambda work, done: done(work())), patch.object(self.form, 'update_episodes_display'):
            self.form.on_all_press(None)
        self.assertEqual([ep['title'] for ep in self.form.current_episodes], ['Episode 1', 'Episode 2', 'Episode 3'])
        self.assertEqual(self.form.current_page, 3)

    def test_selecting_show_loads_only_first_episode_page(self):
        self.form.show_combo = MagicMock(value='Test')
        self.form.show_ids = {'Test': 123}
        self.form.search_input = SimpleNamespace(value='')
        worker = MagicMock()
        worker._episodes_all_loaded = False
        worker.fetch_episodes.return_value = [{'title': 'Episode 1'}]
        with patch.object(self.form, '_network_snapshot', return_value=worker), \
                patch.object(self.form, '_run_network', side_effect=lambda work, done: done(work())), \
                patch.object(self.form, 'update_episodes_display'):
            self.form.load_episodes_for_selected_show()
        worker.fetch_episodes.assert_called_once_with(123, page=1)
        self.assertEqual([episode['title'] for episode in self.form.current_episodes], ['Episode 1'])
        self.assertFalse(self.form._episodes_backfilling)

    def test_search_paginates_with_bounded_pages_and_caches_only_complete_results(self):
        self.form.show_combo = SimpleNamespace(value='All TWiT.tv Shows')
        responses = [
            SimpleNamespace(
                status_code=200,
                json=lambda: {
                    'search': [{'id': '1', 'type': 'episode', 'label': 'AI/User First'}],
                    '_links': {'next': {'href': '?page=2&range=100'}},
                },
            ),
            SimpleNamespace(
                status_code=200,
                json=lambda: {'search': [{'id': '2', 'type': 'episode', 'label': 'AI/User Second'}]},
            ),
        ]
        saves = []
        with patch('twittui.catalog.api_rate_limiter.get', side_effect=responses) as get, \
                patch.object(self.form, 'fetch_show_rss_items', return_value=[]), \
                patch.object(self.form, 'fetch_club_twit_rss_items', return_value=[]), \
                patch.object(self.form, '_save_to_persistent_cache', side_effect=lambda *args: saves.append(args)):
            results = self.form.search_episodes('AI/User', show_name='All TWiT.tv Shows')

        self.assertEqual([episode['id'] for episode in results], ['1', '2'])
        self.assertEqual(get.call_count, 2)
        self.assertIn('/search/AI%2FUser?page=1&range=100', get.call_args_list[0].args[0])
        self.assertIn('page=2&range=100', get.call_args_list[1].args[0])
        self.assertEqual(len(saves), 1)

    def test_search_rejects_untrusted_next_link_and_does_not_cache_partial_results(self):
        self.form.show_combo = SimpleNamespace(value='All TWiT.tv Shows')
        response = SimpleNamespace(
            status_code=200,
            json=lambda: {
                'count': 1000,
                'search': [{'id': '1', 'type': 'episode', 'label': 'AI First'}],
                '_links': {'next': {'href': 'https://attacker.example/search?page=2&range=100'}},
            },
        )
        saves = []
        with patch('twittui.catalog.api_rate_limiter.get', return_value=response) as get, \
                patch.object(self.form, 'fetch_show_rss_items', return_value=[]), \
                patch.object(self.form, 'fetch_club_twit_rss_items', return_value=[]), \
                patch.object(self.form, '_save_to_persistent_cache', side_effect=lambda *args: saves.append(args)):
            results = self.form.search_episodes('AI', show_name='All TWiT.tv Shows')

        self.assertEqual([episode['id'] for episode in results], ['1'])
        get.assert_called_once()
        self.assertNotIn('ai', self.form._api_search_cache)
        self.assertEqual(saves, [])

    def test_all_loads_security_now_archive_progressively_one_page_at_a_time(self):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form.search_input = SimpleNamespace(value='')
        self.form.api_status_label = SimpleNamespace(text='')
        self.form._episodes_cache = {}
        self.form._set_rate_limit_wait = MagicMock()
        self.form.update_episodes_display = MagicMock()
        worker = SimpleNamespace(
            _episodes_all_loaded=False,
            _episodes_from_api=True,
            _episodes_cache={},
            _episode_api_status='',
            _defer_episodes_persist=False,
        )

        def fetch_page(show_id, page):
            self.assertEqual(show_id, 1636)
            worker._episodes_all_loaded = page == 23
            start = (page - 1) * 50
            stop = min(start + 50, 1113)
            return [
                {'id': f'sn-{index}', 'title': f'Security Now {index}'}
                for index in range(start, stop)
            ]

        worker.fetch_episodes = MagicMock(side_effect=fetch_page)
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))

        with patch.object(self.form, '_network_snapshot', return_value=worker):
            self.form.on_all_press(None)
            for page in range(1, 24):
                self.assertTrue(jobs, f'page {page} was not scheduled')
                work, done = jobs.pop(0)
                done(work())
                loaded = min(page * 50, 1113)
                self.assertEqual(worker.fetch_episodes.call_count, page)
                self.assertEqual(len(self.form.current_episodes), loaded)
                if page < 23:
                    self.assertIn(f'{loaded}', self.form.api_status_label.text)

        self.assertEqual(len(self.form.current_episodes), 1113)
        self.assertTrue(self.form._episodes_all_loaded)
        self.assertFalse(self.form._episodes_backfilling)
        self.assertIn('1113', self.form.api_status_label.text)

    def test_all_reports_incomplete_when_page_is_empty_before_archive_end(self):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form.search_input = SimpleNamespace(value='')
        self.form.api_status_label = SimpleNamespace(text='')
        self.form._episodes_cache = {}
        self.form._set_rate_limit_wait = MagicMock()
        self.form.update_episodes_display = MagicMock()
        worker = SimpleNamespace(
            _episodes_all_loaded=False,
            _episodes_from_api=True,
            _episodes_cache={},
            _episode_api_status='',
            _defer_episodes_persist=False,
            fetch_episodes=MagicMock(side_effect=[
                [{'id': 'sn-1', 'title': 'Security Now 1'}],
                [],
            ]),
        )
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))

        with patch.object(self.form, '_network_snapshot', return_value=worker):
            self.form.on_all_press(None)
            first_work, first_done = jobs.pop(0)
            first_done(first_work())
            self.assertEqual(len(self.form.current_episodes), 1)
            second_work, second_done = jobs.pop(0)
            second_done(second_work())

        self.assertEqual(len(self.form.current_episodes), 1)
        self.assertFalse(jobs)
        self.assertFalse(self.form._episodes_all_loaded)
        self.assertFalse(self.form._episodes_backfilling)
        self.assertIn('incomplete', self.form.api_status_label.text.lower())
        self.assertIn('page 2 returned no episodes', self.form.api_status_label.text.lower())

    def test_clear_cache_during_all_page_fetch_prevents_stale_page_persistence(self):
        self.form.show_combo = SimpleNamespace(value='Security Now', items=[])
        self.form.show_ids = {'Security Now': 1636}
        self.form.search_input = SimpleNamespace(value='')
        self.form._set_rate_limit_wait = MagicMock()
        worker = SimpleNamespace(
            _episodes_all_loaded=False,
            _episodes_from_api=True,
            _episode_api_status='',
            _episodes_cache={},
            _defer_episodes_persist=False,
            fetch_episodes=MagicMock(),
            _upsert_persistent_episode_page=MagicMock(),
        )

        def fetch_then_clear(show_id, page):
            self.form.clear_cache()
            return [{'id': 'stale', 'title': 'Stale episode'}]

        worker.fetch_episodes.side_effect = fetch_then_clear
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))

        with patch.object(self.form, '_network_snapshot', return_value=worker):
            self.form.on_all_press(None)
            work, done = jobs.pop(0)
            result = work()
            done(result)

        worker._upsert_persistent_episode_page.assert_not_called()
        self.assertEqual(self.form.current_episodes, [])
        self.assertFalse(jobs)

    def test_selected_show_holds_modal_wait_dialog_until_complete(self):
        self.form.show_combo = MagicMock(value='Test')
        self.form.show_ids = {'Test': 123}
        self.form.search_input = MagicMock(value='')
        self.form._set_rate_limit_wait = MagicMock()
        worker = MagicMock()
        worker.fetch_episodes.return_value = [{'title': 'Episode 1'}]
        worker._episodes_all_loaded = True
        jobs = []
        with patch.object(self.form, '_network_snapshot', return_value=worker), patch.object(self.form, '_run_network', side_effect=lambda work, done: jobs.append((work, done))), patch.object(self.form, 'update_episodes_display'):
            self.form.load_episodes_for_selected_show()
            self.form._set_rate_limit_wait.assert_called_once_with(True)
            self.form._set_rate_limit_wait.reset_mock()
            jobs[0][1](jobs[0][0]())
            self.form._set_rate_limit_wait.assert_called_once_with(False)

    def test_select_show_with_search_loads_catalog(self):
        self.form.search_input = MagicMock(value='query')
        with patch.object(self.form, 'load_episodes_for_selected_show') as load:
            self.form.on_show_select(None)
        load.assert_called_once()

    def test_all_button_clears_search_and_loads_selected_show(self):
        self.form.show_combo = SimpleNamespace(value='Test', items=[])
        self.form.show_ids = {'Test': 123}
        self.form.search_input = SimpleNamespace(value='query')
        with patch.object(self.form, 'load_episodes_for_selected_show') as load:
            self.form.on_all_press(None)
        self.assertEqual(self.form.search_input.value, '')
        load.assert_called_once_with(load_all=True)

    def test_all_button_does_nothing_without_valid_show(self):
        self.form.show_combo = SimpleNamespace(value='', items=[])
        self.form.show_ids = {'Test': 123}
        self.form.search_input = SimpleNamespace(value='query')
        with patch.object(self.form, 'load_episodes_for_selected_show') as load:
            self.form.on_all_press(None)
        self.assertEqual(self.form.search_input.value, 'query')
        load.assert_not_called()

    def test_all_button_supersedes_pending_load_after_show_change(self):
        self.form.show_combo = SimpleNamespace(value='First Show', items=[])
        self.form.show_ids = {'First Show': 123, 'Second Show': 456}
        self.form.search_input = SimpleNamespace(value='active search')
        self.form._episodes_cache = {}
        self.form._set_rate_limit_wait = MagicMock()
        self.form.update_episodes_display = MagicMock()
        jobs = []
        self.form._run_network = lambda work, done: jobs.append((work, done))
        first_worker = SimpleNamespace(
            _episodes_all_loaded=True,
            _episodes_from_api=False,
            _episodes_cache={},
            _defer_episodes_persist=False,
            fetch_episodes=MagicMock(return_value=[{'id': 'first', 'title': 'First show episode'}]),
        )
        second_worker = SimpleNamespace(
            _episodes_all_loaded=True,
            _episodes_from_api=False,
            _episodes_cache={},
            _defer_episodes_persist=False,
            fetch_episodes=MagicMock(return_value=[{'id': 'second', 'title': 'Second show episode'}]),
        )

        with patch.object(self.form, '_network_snapshot', side_effect=[first_worker, second_worker]):
            self.form.load_episodes_for_selected_show()
            self.form.show_combo.value = 'Second Show'
            self.form.on_all_press(None)

            first_result = jobs[0][0]()
            jobs[0][1](first_result)
            second_result = jobs[1][0]()
            jobs[1][1](second_result)

        first_worker.fetch_episodes.assert_not_called()
        second_worker.fetch_episodes.assert_called_once_with(456, page=1)
        self.assertEqual(self.form.search_input.value, '')
        self.assertEqual(self.form.current_episodes, [{'id': 'second', 'title': 'Second show episode'}])

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_selected_show_preserves_pages_on_api_failure(self, get, _load):
        self.form.show_combo = MagicMock(value='Test')
        self.form.show_ids = {'Test': 123}
        self.form.search_input = MagicMock(value='first')
        self.form.api_status_label = MagicMock(text='')
        first, second = MagicMock(status_code=200), MagicMock(status_code=500)
        first.json.return_value = {'episodes': [{'label': 'First'}], '_links': {'next': {'href': '?page=2'}}}
        get.side_effect = [first, second]
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'), patch.object(self.form, '_run_network', side_effect=lambda work, done: done(work())), patch.object(self.form, 'update_episodes_display'):
            self.form.on_all_press(None)
        self.assertEqual([ep['title'] for ep in self.form.current_episodes], ['First'])
        self.assertIn('500', self.form.api_status_label.text)
        self.assertIn('incomplete', self.form.api_status_label.text.lower())
        self.assertEqual(get.call_count, 2)

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_api_failure_message_and_recovery(self, get, _load):
        self.form.api_status_label = MagicMock()
        get.return_value.status_code = 403
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertIn('Triangulation', self.form.fetch_shows())
            self.assertIn('403', self.form.api_status_label.text)
            self.assertIn('fallback', self.form.api_status_label.text.lower())
            get.return_value.status_code = 200
            get.return_value.json.return_value = {'shows': [{'label': 'Security Now', 'id': 1636}]}
            self.form.fetch_shows()
            self.assertEqual(self.form.api_status_label.text, '')

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get', side_effect=ConnectionError('offline'))
    def test_api_exception_message(self, get, _load):
        self.form.api_status_label = MagicMock()
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'):
            self.assertIn('Triangulation', self.form.fetch_shows())
            self.assertIn('failed', self.form.api_status_label.text.lower())

    @patch('twittui_form.load_twittui_dotenv')
    @patch('twittui_form.requests.get')
    def test_rss_only_show_skips_unfiltered_api_request(self, get, _load):
        self.form.show_combo = MagicMock(value='Triangulation')
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'), patch.object(self.form, 'fetch_triangulation_archive', return_value=None), patch.object(self.form, 'fetch_show_rss_items', return_value=[]), patch.object(self.form, 'fetch_club_twit_rss_items', return_value=[]):
            self.form.fetch_episodes(None)
        get.assert_not_called()

    @patch('twittui_form.load_twittui_dotenv')
    def test_rss_only_show_loads_episodes(self, _load):
        self.form.show_combo = MagicMock(value='Triangulation')
        with patch.object(self.form, 'get_api_app_id', return_value='id'), patch.object(self.form, 'get_api_app_key', return_value='key'), patch.object(self.form, 'fetch_triangulation_archive', return_value=None), patch.object(self.form, 'fetch_show_rss_items', return_value=[{'title': 'Triangulation 421'}]) as feed:
            episodes = self.form.fetch_episodes(None)
        self.assertEqual(episodes[0]['title'], 'Triangulation 421')
        self.assertEqual(feed.call_args.args[0], 'Triangulation')

    @patch('twittui_form.requests.get')
    def test_archive_pagination_and_order(self, get):
        def response(page):
            result = MagicMock()
            result.text = (f'<input class="page-number-input" max="2">'
                           f'<a href="/shows/triangulation/episodes/{page}?autostart=false">'
                           f'<span class="date">Jan 19 2011</span> - Episode &amp; {page}<br /></a>')
            return result

        get.side_effect = lambda url, params, timeout: response(3 - params['page'])
        self.form.sort_order_button = MagicMock(text='Ascending')
        first = self.form.fetch_triangulation_archive(1)
        self.assertEqual(first[0]['number'], '1')
        self.assertEqual(first[0]['title'], 'Episode & 1')
        self.assertEqual(first[0]['date'], '2011-01-19')
        self.assertEqual(self.form.fetch_triangulation_archive(2)[0]['number'], '2')
        self.assertEqual(self.form.fetch_triangulation_archive(3), [])
        self.form.sort_order_button.text = 'Descending'
        self.assertEqual(self.form.fetch_triangulation_archive(1)[0]['number'], '2')

    @patch('twittui_form.load_twittui_dotenv')
    def test_archive_failure_does_not_mix_pagination_sources(self, _load):
        self.form.show_combo = MagicMock(value='Triangulation')
        with patch.object(self.form, 'get_api_app_id', return_value=''), patch.object(self.form, 'fetch_triangulation_archive', side_effect=[[{'number': '1'}], None]), patch.object(self.form, 'fetch_show_rss_items') as rss:
            self.assertEqual(self.form.fetch_episodes(None, 1)[0]['number'], '1')
            self.assertEqual(self.form.fetch_episodes(None, 2), [])
            rss.assert_not_called()


if __name__ == '__main__':
    unittest.main()