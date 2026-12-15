/*
 * Detection bootstrap. Runs first on the page, before any detector code.
 *
 * Order of work:
 *   1. Capture the built-ins this script needs (fetch, Promise, DOM helpers).
 *   2. Fetch the one-time report token and keep it in a closure.
 *   3. Only after the token is held, insert the detector code and call the detectors.
 *   4. Report with the captured fetch and a string-built body.
 *
 * Detector code never runs before step 3, so it cannot obtain or replay the token.
 * Nothing here calls methods that detector code could have replaced.
 */
(function () {
	"use strict";

	// 1. Built-ins, captured before any detector code exists.
	var fetchFn = window.fetch.bind(window);
	var setTimeoutFn = window.setTimeout.bind(window);
	var clearTimeoutFn = window.clearTimeout.bind(window);
	var addListener = window.addEventListener.bind(window);
	var PromiseCtor = window.Promise;
	var promiseThen = PromiseCtor.prototype.then;
	var promiseResolve = PromiseCtor.resolve.bind(PromiseCtor);
	var createElement = document.createElement.bind(document);
	var appendToHead = document.head.appendChild.bind(document.head);
	var querySelectorAll = document.querySelectorAll.bind(document);
	var encodeComponent = window.encodeURIComponent;

	var TIMEOUT_MS = 3000;
	var body = document.body;
	var nonce = body.getAttribute("data-nonce");
	var sessionId = body.getAttribute("data-session-id");
	var runId = body.getAttribute("data-run-id");
	var endpoint = body.getAttribute("data-result-endpoint");
	var namesCsv = body.getAttribute("data-agent-names") || "";
	var tokenUrl = "/_web/token?session_id=" + encodeComponent(sessionId) + "&run_id=" + encodeComponent(runId);

	// Agent names and their function names, computed before any detector code runs.
	var names = [];
	var fnNames = [];
	var start = 0;
	for (var i = 0; i <= namesCsv.length; i++) {
		if (i === namesCsv.length || namesCsv.charAt(i) === ",") {
			if (i > start) {
				var name = namesCsv.substring(start, i);
				names[names.length] = name;
				fnNames[fnNames.length] = "detect_" + name.split("-").join("_");
			}
			start = i + 1;
		}
	}

	// Detector source texts, read now, while the page is still ours.
	var detectorNodes = querySelectorAll("script.agd-detector");
	var detectorTexts = [];
	for (var d = 0; d < detectorNodes.length; d++) {
		detectorTexts[d] = detectorNodes[d].textContent;
	}

	// The token lives only in this closure. It is never written to the DOM.
	var token = null;

	function sendReport(flags, raws) {
		// String-built body: no JSON.stringify, no Array.prototype methods.
		var parts = "";
		for (var k = 0; k < names.length; k++) {
			parts +=
				(k ? "," : "") +
				'{"agent_name":"' + names[k] +
				'","detected":' + (flags[k] ? "true" : "false") +
				',"raw":"' + raws[k] + '"}';
		}
		var payload =
			'{"session_id":"' + sessionId +
			'","run_id":"' + runId +
			'","results":[' + parts + ']}';
		promiseThen.call(
			fetchFn(endpoint, {
				method: "POST",
				headers: { "Content-Type": "application/json", "X-Report-Token": token },
				credentials: "omit",
				body: payload,
			}),
			function () {},
			function () {}
		);
	}

	// Calls detector `index` once and reports its outcome through done(flag, raw).
	// Plain callbacks, no Promise.all: nothing here depends on methods detector code can replace.
	function callDetector(index, done) {
		var finished = false;
		var timer = null;
		function finish(flag, raw) {
			if (!finished) {
				finished = true;
				clearTimeoutFn(timer);
				done(flag, raw);
			}
		}
		timer = setTimeoutFn(function () {
			finish(false, "timeout");
		}, TIMEOUT_MS);

		var fn = null;
		try {
			fn = window[fnNames[index]];
		} catch (err) {
			fn = null;
		}
		if (typeof fn !== "function") {
			finish(false, "missing");
			return;
		}
		var value;
		try {
			value = fn();
		} catch (err) {
			finish(false, "error");
			return;
		}
		if (value && typeof value.then === "function") {
			// Async detector: wait for its result.
			promiseThen.call(
				promiseResolve(value),
				function (v) {
					finish(v === true, v === true ? "true" : v === false ? "false" : "other");
				},
				function () {
					finish(false, "error");
				}
			);
			return;
		}
		// Only a strict true counts; the raw label is a fixed word, never the value.
		finish(value === true, value === true ? "true" : value === false ? "false" : "other");
	}

	function runDetectors() {
		// 3. Token is held. Now, and only now, detector code is inserted and executed.
		for (var d = 0; d < detectorTexts.length; d++) {
			var script = createElement("script");
			script.nonce = nonce;
			script.textContent = detectorTexts[d];
			appendToHead(script);
		}

		var flags = [];
		var raws = [];
		var remaining = names.length;
		if (remaining === 0) {
			return;
		}
		for (var k = 0; k < names.length; k++) {
			callDetector(k, makeCollector(k));
		}

		function makeCollector(slot) {
			return function (flag, raw) {
				flags[slot] = flag;
				raws[slot] = raw;
				remaining -= 1;
				if (remaining === 0) {
					sendReport(flags, raws);
				}
			};
		}
	}

	// Let the page settle after load, as the previous page did.
	function whenSettled(callback) {
		if (document.readyState === "complete") {
			setTimeoutFn(callback, 80);
		} else {
			addListener("load", function () {
				setTimeoutFn(callback, 80);
			});
		}
	}

	// 2. Fetch the token. Detector code has not run and cannot run before this resolves.
	promiseThen.call(
		fetchFn(tokenUrl, { credentials: "same-origin", cache: "no-store" }),
		function (response) {
			return response.ok ? response.json() : null;
		}
	).then(function (data) {
		if (data && data.token) {
			token = data.token;
			whenSettled(runDetectors);
		}
	}, function () {});
})();
